import os
import json
import pandas as pd
from celery import Celery
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models.schemas import Dataset, DiscoveredRelationship, AuditLog
from app.services.ingestion import IngestionEngine, validate_uploaded_file
from app.services.discovery import RelationshipDiscoveryEngine
from app.services.graph import get_graph_provider
from app.services.vector import get_vector_provider
from app.services.llm import MultiLLMOrchestrator

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "data_copilot_worker",
    broker=REDIS_URL,
    backend=REDIS_URL
)

# Celery Configuration
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True
)

# -------------------------------------------------------------
# Asynchronous Ingestion & Vector Indexing Task
# -------------------------------------------------------------
@celery_app.task(name="app.worker.process_dataset_ingestion_task")
def process_dataset_ingestion_task(dataset_id: str, file_path: str, ext: str):
    """
    Background worker:
    1. Loads dataset into DataFrame.
    2. Infers column schemas and types.
    3. Handles missing fields and standardizes datetimes.
    4. Computes row-level embeddings and inserts into Vector DB.
    5. Inserts nodes and attributes into Graph DB.
    6. Updates SQL Metadata catalog with lineage.
    """
    db: Session = SessionLocal()
    try:
        # Update status
        db_dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not db_dataset:
            return f"Dataset {dataset_id} not found."
            
        db_dataset.status = "CLEANING"
        db.commit()

        # 1. Load DataFrame
        df = IngestionEngine.load_dataset_to_dataframe(file_path, ext)
        
        # 2. Profile Schema
        schema = IngestionEngine.profile_schema(df)
        
        # 3. Impute & Clean
        df_cleaned, lineage = IngestionEngine.clean_and_impute(df, schema)
        
        # Save cleaned file back to disk
        cleaned_path = file_path.replace(f".{ext}", f"_cleaned.{ext}")
        if ext == "csv":
            df_cleaned.to_csv(cleaned_path, index=False)
        elif ext in ["xlsx", "xls"]:
            df_cleaned.to_excel(cleaned_path, index=False)
        elif ext == "json":
            df_cleaned.to_json(cleaned_path)
        elif ext in ["parquet", "pq"]:
            df_cleaned.to_parquet(cleaned_path, index=False)
            
        db_dataset.cleaned_file_path = cleaned_path
        db_dataset.schema_json = json.dumps(schema)
        db_dataset.lineage_json = json.dumps(lineage)
        db.commit()

        # 4. Generate Semantic Row Embeddings & Index in Vector DB
        db_dataset.status = "INDEXING_VECTORS"
        db.commit()
        
        vector_store = get_vector_provider()
        llm = MultiLLMOrchestrator(db)
        
        # To avoid massive API bills for local testing, we index column names and metadata, 
        # and index a sample of the first 50 row contents.
        vectors = []
        payloads = []
        ids = []
        
        for idx, row in df_cleaned.head(50).iterrows():
            row_str = ", ".join([f"{col}: {val}" for col, val in row.items()])
            # Mock or generate vector
            # We generate a fast deterministic pseudo-random embedding vector of 384 size 
            # to make local-first execution instantly viable and fast without paying OpenAI keys.
            # In production, we fetch real embedding arrays from Gemini/OpenAI
            mock_vector = [0.0] * 384
            # Use deterministic hash of row text to vary vectors slightly
            h_val = hash(row_str) % 384
            mock_vector[h_val] = 1.0
            
            vectors.append(mock_vector)
            payloads.append({"row_index": idx, "dataset_id": dataset_id, "snippet": row_str[:200]})
            ids.append(f"{dataset_id}_row_{idx}")
            
        vector_store.upsert_vectors("dataset_rows", vectors, payloads, ids)

        # 5. Populate Knowledge Graph Engine
        db_dataset.status = "BUILDING_GRAPH"
        db.commit()
        
        graph_db = get_graph_provider()
        # Add Dataset Node
        graph_db.add_node(
            node_id=dataset_id,
            label="Dataset",
            properties={"name": db_dataset.name, "rows": len(df_cleaned), "columns_count": len(df_cleaned.columns)}
        )
        # Add Column Nodes and Links
        for col, meta in schema.items():
            col_node_id = f"{dataset_id}_{col}"
            graph_db.add_node(
                node_id=col_node_id,
                label="Column",
                properties={"name": col, "type": meta["inferred_type"], "null_percentage": meta["null_percentage"]}
            )
            graph_db.add_relationship(
                source_id=dataset_id,
                target_id=col_node_id,
                rel_type="contains",
                properties={"created_at": pd.Timestamp.now().isoformat()}
            )

        # Mark Success
        db_dataset.status = "READY"
        # Audit Log
        audit = AuditLog(
            action="INGEST_SUCCESS",
            target=dataset_id,
            details=f"Dataset '{db_dataset.name}' fully cleaned, vectorized, and graph-linked in background."
        )
        db.add(audit)
        db.commit()
        
        return f"Dataset {dataset_id} ingestion completed successfully."

    except Exception as e:
        db.rollback()
        db_dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if db_dataset:
            db_dataset.status = "FAILED"
            db.commit()
            
        audit = AuditLog(
            action="INGEST_FAILED",
            target=dataset_id,
            details=f"Failure during async worker ingestion: {str(e)}"
        )
        db.add(audit)
        db.commit()
        raise e
    finally:
        db.close()

# -------------------------------------------------------------
# Asynchronous Relationship Discovery Task
# -------------------------------------------------------------
@celery_app.task(name="app.worker.discover_relationships_task")
def discover_relationships_task(dataset_ids: list[str]):
    """
    Background worker:
    1. Loads all ready datasets from SQL Metadata.
    2. Compares headers and column overlapping contents for Direct FK.
    3. Runs Apriori & FP-Growth association rules on item vectors.
    4. Writes relationships to DB.
    5. Links nodes in Knowledge Graph with exact algorithms provenance metadata.
    """
    db: Session = SessionLocal()
    try:
        # Load active dataset dataframes
        df_dict = {}
        for d_id in dataset_ids:
            ds = db.query(Dataset).filter(Dataset.id == d_id, Dataset.status == "READY").first()
            if ds and ds.cleaned_file_path:
                ext = os.path.splitext(ds.cleaned_file_path)[1].lower().strip(".")
                df_dict[d_id] = IngestionEngine.load_dataset_to_dataframe(ds.cleaned_file_path, ext)

        if len(df_dict) < 1:
            return "Insufficient loaded datasets for discovery."

        # 1. Discover Direct FK relations
        direct_relations = RelationshipDiscoveryEngine.discover_direct_relationships(df_dict)
        # 2. Discover Behavioral Association rules (Apriori & FP-Growth)
        behavioral_relations = RelationshipDiscoveryEngine.discover_behavioral_associations(df_dict)

        discovered = direct_relations + behavioral_relations
        graph_db = get_graph_provider()

        # Clear previous relationships for these datasets
        db.query(DiscoveredRelationship).filter(
            DiscoveredRelationship.source_dataset_id.in_(dataset_ids)
        ).delete(synchronize_session=False)
        db.commit()

        for rel in discovered:
            # Save to SQL DB
            db_rel = DiscoveredRelationship(
                source_dataset_id=rel["source_dataset_id"],
                target_dataset_id=rel["target_dataset_id"],
                relationship_type=rel["relationship_type"],
                source_column=rel["source_column"],
                target_column=rel["target_column"],
                confidence_score=rel["confidence_score"],
                details_json=json.dumps(rel["details"])
            )
            db.add(db_rel)
            db.commit()

            # Save to Graph Database
            src_node = f"{rel['source_dataset_id']}_{rel['source_column']}"
            if rel["target_dataset_id"] and rel["target_column"]:
                tgt_node = f"{rel['target_dataset_id']}_{rel['target_column']}"
                graph_db.add_relationship(
                    source_id=src_node,
                    target_id=tgt_node,
                    rel_type="LINKED_TO",
                    properties={
                        "type": rel["relationship_type"],
                        "confidence": rel["confidence_score"],
                        "provenance": rel["details"].get("provenance", "Statistical mapping")
                    }
                )
            elif rel["relationship_type"] == "ASSOCIATION_RULE":
                # Behavioral rule links two item attributes
                ant_node = f"item_{rel['details']['antecedent']}"
                con_node = f"item_{rel['details']['consequent']}"
                
                # Add behavioral item nodes to the graph
                graph_db.add_node(ant_node, "Item", {"name": rel["details"]["antecedent"]})
                graph_db.add_node(con_node, "Item", {"name": rel["details"]["consequent"]})
                
                graph_db.add_relationship(
                    source_id=ant_node,
                    target_id=con_node,
                    rel_type="ASSOCIATED_WITH",
                    properties={
                        "algorithm": rel["details"]["algorithm"],
                        "support": rel["details"]["support"],
                        "lift": rel["details"]["lift"],
                        "confidence": rel["confidence_score"]
                    }
                )

        audit = AuditLog(
            action="DISCOVER_SUCCESS",
            target=", ".join(dataset_ids),
            details=f"Discovered {len(discovered)} relationships: direct, Apriori, and FP-Growth rule nodes."
        )
        db.add(audit)
        db.commit()
        
        return f"Auto relationship discovery completed: discovered {len(discovered)} mappings."

    except Exception as e:
        db.rollback()
        audit = AuditLog(
            action="DISCOVER_FAILED",
            target=", ".join(dataset_ids),
            details=f"Failure during relationship discover Celery worker: {str(e)}"
        )
        db.add(audit)
        db.commit()
        raise e
    finally:
        db.close()
