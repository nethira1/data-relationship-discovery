from sqlalchemy import Column, String, Integer, Float, DateTime, Text, ForeignKey, Boolean, text
from sqlalchemy.sql import func
from app.database import Base

class Dataset(Base):
    __tablename__ = "datasets"

    id = Column(String, primary_key=True, index=True)
    name = Column(String, nullable=False)
    file_path = Column(String, nullable=False)
    cleaned_file_path = Column(String, nullable=True)
    file_size = Column(Integer, nullable=False)
    status = Column(String, default="INGESTED")  # INGESTED, CLEANING, READY, FAILED
    schema_json = Column(Text, nullable=True)  # Inferred column types, null counts, stats
    lineage_json = Column(Text, default="[]")  # History of transformations applied
    created_at = Column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))

class DiscoveredRelationship(Base):
    __tablename__ = "discovered_relationships"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_dataset_id = Column(String, ForeignKey("datasets.id"), nullable=False)
    target_dataset_id = Column(String, ForeignKey("datasets.id"), nullable=True)
    relationship_type = Column(String, nullable=False)  # DIRECT_FK, ASSOCIATION_RULE, SEMANTIC, PROBABILISTIC
    source_column = Column(String, nullable=False)
    target_column = Column(String, nullable=True)
    confidence_score = Column(Float, nullable=False)
    details_json = Column(Text, nullable=True)  # Support, lift, fuzzy matching ratio, provenance metadata
    created_at = Column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))

class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, default="system_user")
    action = Column(String, nullable=False)  # UPLOAD, CLEAN, DISCOVER, QUERY_LLM, DELETE
    target = Column(String, nullable=False)   # Dataset ID, Table Name, etc.
    details = Column(Text, nullable=True)
    timestamp = Column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))

class TokenCostLog(Base):
    __tablename__ = "token_cost_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, default="system_user")
    provider = Column(String, nullable=False)
    model = Column(String, nullable=False)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    cost_usd = Column(Float, default=0.0)
    latency_ms = Column(Integer, default=0)
    timestamp = Column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))

class SemanticCache(Base):
    __tablename__ = "semantic_caches"

    id = Column(Integer, primary_key=True, autoincrement=True)
    prompt_hash = Column(String, unique=True, index=True)
    prompt_text = Column(String, nullable=False)
    response_text = Column(Text, nullable=False)
    embedding_json = Column(Text, nullable=False)  # Embedding vector representation
    created_at = Column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))

class AgentTraceLog(Base):
    __tablename__ = "agent_trace_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trace_id = Column(String, index=True, nullable=False)
    agent_name = Column(String, nullable=False)
    step_name = Column(String, nullable=False)
    input_data = Column(Text, nullable=True)
    output_data = Column(Text, nullable=True)
    timestamp = Column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))

class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True)  # uuid
    email = Column(String, unique=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    role = Column(String, default="analyst")  # admin | analyst | viewer
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))

class APIKey(Base):
    __tablename__ = "api_keys"
    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"))
    name = Column(String, nullable=False)
    key_hash = Column(String, unique=True, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))
