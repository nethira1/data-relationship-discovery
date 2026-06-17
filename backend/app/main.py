import os
from dotenv import load_dotenv
load_dotenv()

import json
import uuid
import shutil
from fastapi import FastAPI, Depends, UploadFile, File, Form, HTTPException, BackgroundTasks, WebSocket, WebSocketDisconnect, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
import pandas as pd

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from sentence_transformers import SentenceTransformer

# Core App Imports
from app.database import engine, get_db, Base
from app.models.schemas import Dataset, DiscoveredRelationship, AuditLog, TokenCostLog, AgentTraceLog, User
from app.services.ingestion import validate_uploaded_file, IngestionEngine
from app.services.vector import get_vector_provider
from app.services.graph import get_graph_provider
from app.services.llm import MultiLLMOrchestrator, SecurityShield
from app.services.agents import AgentOrchestrator
from app.services.analytics import AdvancedAnalyticsService
from app.services.rag import RAGPipeline

# Auth Imports
from app.api.auth_router import auth_router
from app.dependencies import get_current_user

if not os.getenv("SECRET_KEY"):
    raise Exception("SECRET_KEY environment variable is required for production.")

# Create database tables automatically
try:
    Base.metadata.create_all(bind=engine)
except Exception as e:
    print(f"Database schema creation failed: {e}")

app = FastAPI(
    title="Data Relationship Discovery Copilot API",
    description="Enterprise-grade AI SaaS metadata and correlation engine.",
    version="1.0.0"
)

if not os.getenv("GROQ_API_KEY"):
    print("WARNING: GROQ_API_KEY not set. Chat features will not work.")

@app.on_event("startup")
def startup_event():
    db = next(get_db())
    if db.query(Dataset).count() == 0:
        print("No datasets found. Auto-loading samples...")
        sample_dir = "data/samples"
        if os.path.exists(sample_dir):
            for file_name in ["customers.csv", "transactions.csv", "subscriptions.csv"]:
                file_path = os.path.join(sample_dir, file_name)
                if os.path.exists(file_path):
                    # We will copy it to uploads to mimic normal flow
                    ext = "csv"
                    dataset_id = f"ds_{uuid.uuid4().hex[:8]}"
                    saved_path = os.path.join("uploads", f"{dataset_id}.{ext}")
                    os.makedirs("uploads", exist_ok=True)
                    shutil.copy(file_path, saved_path)
                    
                    new_ds = Dataset(
                        id=dataset_id,
                        name=file_name,
                        file_path=saved_path,
                        file_size=os.path.getsize(saved_path),
                        status="INGESTED",
                        schema_json="{}"
                    )
                    db.add(new_ds)
            db.commit()
            
            from app.worker import process_dataset_ingestion_task
            for ds in db.query(Dataset).all():
                process_dataset_ingestion_task(ds.id, ds.file_path, "csv")
                
            print("Auto-loaded sample datasets.")

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="")

UPLOAD_DIR = "./uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Initialize single sentence transformer for the main API process
_embedding_model = SentenceTransformer('all-MiniLM-L6-v2')

# -------------------------------------------------------------
# REST Endpoints
# -------------------------------------------------------------

@app.get("/")
def read_root():
    return {"status": "ONLINE", "service": "Data Relationship Discovery Copilot API"}

@app.get("/api/test-llm")
def test_llm(db: Session = Depends(get_db)):
    try:
        provider = MultiLLMOrchestrator(db).providers.get("groq")
        if not provider:
            return {"status": "error", "message": "Groq provider not configured."}
        text, _, _ = provider.generate("Say hello in one sentence")
        return {"status": "ok", "provider": "groq", "response": text}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/api/datasets")
def list_datasets(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    datasets = db.query(Dataset).order_by(Dataset.created_at.desc()).all()
    return [
        {
            "id": d.id,
            "name": d.name,
            "file_size": d.file_size,
            "status": d.status,
            "schema": json.loads(d.schema_json) if d.schema_json else {},
            "lineage": json.loads(d.lineage_json) if d.lineage_json else [],
            "created_at": d.created_at
        }
        for d in datasets
    ]

@app.post("/api/datasets/upload")
@limiter.limit("10/minute")
async def upload_dataset(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        temp_content = await file.read()
        file_size = len(temp_content)
        await file.seek(0)
        
        ext = validate_uploaded_file(file.filename, file_size, file.content_type)
        
        dataset_id = f"ds_{uuid.uuid4().hex[:8]}"
        saved_file_name = f"{dataset_id}.{ext}"
        saved_path = os.path.join(UPLOAD_DIR, saved_file_name)
        
        with open(saved_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        new_dataset = Dataset(
            id=dataset_id,
            name=file.filename,
            file_path=saved_path,
            file_size=file_size,
            status="INGESTED",
            lineage_json=json.dumps([{
                "timestamp": pd.Timestamp.now().isoformat(),
                "action": "UPLOAD_RAW",
                "reason": "Securely uploaded and validated file payload."
            }])
        )
        db.add(new_dataset)
        
        audit = AuditLog(
            user_id=current_user.id,
            action="UPLOAD",
            target=dataset_id,
            details=f"File uploaded: {file.filename} ({round(file_size/1024, 2)} KB)"
        )
        db.add(audit)
        db.commit()

        celery_enabled = os.getenv("CELERY_ENABLED", "false").lower() == "true"
        if celery_enabled:
            from app.worker import process_dataset_ingestion_task
            process_dataset_ingestion_task.delay(dataset_id, saved_path, ext)
        else:
            from app.worker import process_dataset_ingestion_task
            background_tasks.add_task(process_dataset_ingestion_task, dataset_id, saved_path, ext)
            
        return {
            "status": "SUCCESS",
            "message": "Dataset successfully uploaded and queued for cleaning/indexing.",
            "dataset_id": dataset_id,
            "processing_mode": "Celery" if celery_enabled else "FastAPI-Background-Thread"
        }
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Internal Upload Failure: {str(e)}")

from fastapi import Body

@app.post("/api/datasets/discover")
@limiter.limit("5/minute")
def trigger_relationship_discovery(
    request: Request,
    background_tasks: BackgroundTasks,
    dataset_ids: list[str] = Body(..., embed=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    ready_datasets = db.query(Dataset).filter(Dataset.id.in_(dataset_ids), Dataset.status == "READY").all()
    if len(ready_datasets) != len(dataset_ids):
        raise HTTPException(status_code=400, detail="One or more specified datasets are not in 'READY' status.")
        
    celery_enabled = os.getenv("CELERY_ENABLED", "false").lower() == "true"
    if celery_enabled:
        from app.worker import discover_relationships_task
        discover_relationships_task.delay(dataset_ids)
    else:
        from app.worker import discover_relationships_task
        background_tasks.add_task(discover_relationships_task, dataset_ids)
        
    return {
        "status": "QUEUED",
        "message": "Asynchronous relationship discovery job started."
    }

@app.get("/api/relationships")
def get_discovered_relationships(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rels = db.query(DiscoveredRelationship).order_by(DiscoveredRelationship.confidence_score.desc()).all()
    return [
        {
            "id": r.id,
            "source_dataset_id": r.source_dataset_id,
            "target_dataset_id": r.target_dataset_id,
            "relationship_type": r.relationship_type,
            "source_column": r.source_column,
            "target_column": r.target_column,
            "confidence_score": r.confidence_score,
            "details": json.loads(r.details_json) if r.details_json else {}
        }
        for r in rels
    ]

@app.post("/api/chat")
@limiter.limit("30/minute")
async def conversational_copilot_chat(
    request: Request,
    prompt: str = Form(...),
    chat_history: str = Form("[]"),
    user_id: str = Form("system_user"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if SecurityShield.is_prompt_injection(prompt):
        raise HTTPException(status_code=400, detail="Security violation: Potential prompt injection detected.")

    ready_datasets = db.query(Dataset).filter(Dataset.status == "READY").all()
    dataset_ids = [ds.id for ds in ready_datasets]
    
    schema_summaries = []
    for ds in ready_datasets:
        sch_data = json.loads(ds.schema_json) if ds.schema_json else {}
        schema_summaries.append({
            "dataset_id": ds.id,
            "dataset_name": ds.name,
            "columns": [{"name": k, "type": v["inferred_type"]} for k, v in sch_data.items()]
        })

    # Execute RAG Pipeline
    vector_store = get_vector_provider()
    rag = RAGPipeline(vector_store, _embedding_model)
    retrieved = await rag.retrieve(prompt, dataset_ids=dataset_ids)
    reranked = rag.rerank(prompt, retrieved)
    system_instruction = rag.build_context_prompt(prompt, reranked, schema_summaries)

    orchestrator = AgentOrchestrator(db)
    result = orchestrator.execute_crew_workflow(prompt=prompt, schema_context=system_instruction, chat_history=chat_history)
    
    audit = AuditLog(
        user_id=current_user.id,
        action="QUERY_LLM",
        target="copilot_chat",
        details=f"Prompt: {prompt[:100]} | Trace: {result['trace_id']}"
    )
    db.add(audit)
    db.commit()

    return {
        "status": "SUCCESS",
        "trace_id": result["trace_id"],
        "response": result["final_response"],
        "agent_traces": result["agent_runs"]
    }

@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket, db: Session = Depends(get_db)):
    await websocket.accept()
    # Note: Implementing JWT auth via WebSocket requires parsing token from headers or query parameters
    # For this implementation, we will accept the connection and rely on token passage if needed.
    try:
        while True:
            data = await websocket.receive_json()
            query = data.get("prompt", "")
            provider_preference = data.get("provider", None)
            
            if not query:
                continue
            if SecurityShield.is_prompt_injection(query):
                await websocket.send_json({"type": "error", "message": "Security violation detected."})
                continue
            
            ready_datasets = db.query(Dataset).filter(Dataset.status == "READY").all()
            schema_summaries = []
            for ds in ready_datasets:
                sch_data = json.loads(ds.schema_json) if ds.schema_json else {}
                schema_summaries.append({
                    "dataset_id": ds.id,
                    "dataset_name": ds.name,
                    "columns": [{"name": k, "type": v["inferred_type"]} for k, v in sch_data.items()]
                })
                
            vector_store = get_vector_provider()
            rag = RAGPipeline(vector_store, _embedding_model)
            retrieved = await rag.retrieve(query, dataset_ids=[ds.id for ds in ready_datasets])
            reranked = rag.rerank(query, retrieved)
            system_instruction = rag.build_context_prompt(query, reranked, schema_summaries)
            
            llm = MultiLLMOrchestrator(db)
            full_response = ""
            
            # Using orchestrator stream fallback if needed
            async for token in llm.stream_response(query, system_instruction=system_instruction, provider=provider_preference):
                full_response += token
                await websocket.send_json({"type": "token", "content": token})
                
            await websocket.send_json({"type": "done", "full_response": full_response})
            
            audit = AuditLog(
                action="WS_CHAT_QUERY",
                target="websocket_chat",
                details=f"Prompt: {query[:100]}"
            )
            db.add(audit)
            db.commit()
            
    except WebSocketDisconnect:
        pass
    except Exception as e:
        await websocket.send_json({"type": "error", "message": str(e)})

@app.get("/api/analytics/churn")
def get_churn_predictions(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    ready_datasets = db.query(Dataset).filter(Dataset.status == "READY").all()
    target_dataset = None
    
    for ds in ready_datasets:
        sch_data = json.loads(ds.schema_json) if ds.schema_json else {}
        columns_lower = [k.lower() for k in sch_data.keys()]
        if any("churn" in c for c in columns_lower):
            target_dataset = ds
            break
            
    if not target_dataset:
        raise HTTPException(
            status_code=400,
            detail="Could not find any uploaded dataset containing a 'Churn' column."
        )
        
    ext = os.path.splitext(target_dataset.cleaned_file_path)[1].lower().strip(".")
    c_df = IngestionEngine.load_dataset_to_dataframe(target_dataset.cleaned_file_path, ext)
    res = AdvancedAnalyticsService.predict_churn(c_df)
    return res

@app.get("/api/analytics/segmentation")
def get_customer_segmentation(dataset_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    ds = db.query(Dataset).filter(Dataset.id == dataset_id, Dataset.status == "READY").first()
    if not ds:
        raise HTTPException(status_code=400, detail="Dataset not found or not ready.")
        
    ext = os.path.splitext(ds.cleaned_file_path)[1].lower().strip(".")
    df = IngestionEngine.load_dataset_to_dataframe(ds.cleaned_file_path, ext)
    res = AdvancedAnalyticsService.segment_customers(df, num_clusters=3)
    return res

@app.get("/api/observability/traces")
def get_observability_traces(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    costs = db.query(TokenCostLog).order_by(TokenCostLog.timestamp.desc()).limit(50).all()
    traces = db.query(AgentTraceLog).order_by(AgentTraceLog.timestamp.desc()).limit(50).all()
    audits = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(50).all()
    
    total_cost = sum([c.cost_usd for c in costs])
    return {
        "aggregated_usage": {
            "total_calls": len(costs),
            "total_cost_usd": round(total_cost, 6),
            "average_latency_ms": int(sum([c.latency_ms for c in costs]) / len(costs)) if costs else 0
        },
        "token_costs": [{"id": c.id, "provider": c.provider, "model": c.model, "cost_usd": c.cost_usd} for c in costs],
        "agent_execution_chain": [{"trace_id": t.trace_id, "step_name": t.step_name} for t in traces],
        "audit_logs": [{"action": a.action, "target": a.target, "timestamp": a.timestamp} for a in audits]
    }
