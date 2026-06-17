# Data Relationship Discovery Copilot

Welcome to **Data Relationship Discovery Copilot**—a production-grade enterprise AI intelligence platform designed to ingest arbitrary datasets, automatically audit and clean schemas, map direct and complex behavioral relationships, maintain a persistent Knowledge Graph, and serve structured predictive insights through an asynchronous multi-agent crew.

This system is built using a **Dual-Mode Engine Architecture**, enabling both zero-install local SQLite/NetworkX execution and scalable production deployments via PostgreSQL, Qdrant, and Neo4j.

---.venv\Scripts\Activate.ps1

## Technical Features

1. **Dataset Ingestion & Cleaning Engine (`ingestion.py`)**:
   - Automated type inference (Datetime, ID, Categorical, Integer, Float, String).
   - Robust missing value imputation (Median for numerical fields, Mode for categories).
   - Clean, sandboxed validation: restricts size (50MB cap) and sanitizes headers.
   - Column Lineage tracker: logs every operation in a serializable audit history.
   
2. **Auto Relationship Discovery Engine (`discovery.py`)**:
   - **Apriori Algorithm**: Pure Python candidate itemsets extraction.
   - **FP-Growth Algorithm**: Prefix-tree frequent pattern mining for high-throughput records.
   - **Fuzzy Header Matcher**: Pairwise Levenshtein metric overlays for foreign key mapping.
   
3. **Dual-Mode Database Adaptations**:
   - **Graph Database (`graph.py`)**: Zero-dependency local `NetworkX` in-memory graph persistent engine + Cypher-driven `Neo4j` enterprise cluster connectors.
   - **Vector Database (`vector.py`)**: Local NumPy matrix cosine similarity + high-throughput remote `Qdrant` client configurations.

4. **Multi-LLM Provider & Orchestration Layer (`llm.py`)**:
   - High-speed default execution via **Gemini Flash**.
   - Deep reasoning failover via **OpenAI GPT-4**.
   - Analytical summarizations via **Claude 3.5 Sonnet**.
   - Offline, air-gapped local execution via **Ollama Llama-3**.
   - Failover looping, rate-limit retries, and token-cost guardrails ($10 per-user budget ceiling).
   - Prompt Injection Shield and Semantic Cache query loops.

5. **Multi-Agent System (`agents.py`)**:
   - Custom async state machine routing representing the agent crew paradigm.
   - Seven specialized agents: Cleaner, Schema, Discovery, Analytics, Predictor, Visualizer, Recommender.
   - Trace Observability records showing execution chain steps.

6. **High-Density Dashboard (`page.tsx`)**:
   - Slate & Zinc high-contrast layouts inspired by Linear, Palantir, and Vercel.
   - Inline dataset catalog, detailed schema tables, discovered mapping parameters, and predictive churn risk graphs.

---

## Directory Structure

```
data-relationship-discovery-copilot/
├── backend/
│   ├── app/
│   │   ├── models/schemas.py     # SQLAlchemy DB Tables
│   │   ├── services/
│   │   │   ├── ingestion.py      # Cleans, types & matches headers
│   │   │   ├── discovery.py      # Apriori & FP-Growth engines
│   │   │   ├── graph.py          # Neo4j & NetworkX dual graphs
│   │   │   ├── vector.py         # SQLite & Qdrant dual vectors
│   │   │   ├── llm.py            # Gemini, OpenAI failovers & Shields
│   │   │   ├── agents.py         # Custom multi-agent orchestrator
│   │   │   └── analytics.py      # Churn Risk & KMeans clusterers
│   │   ├── main.py               # FastAPI gateway routes
│   │   └── database.py           # DB engine configs
│   ├── worker.py                 # Background Celery task routes
│   ├── requirements.txt          # Python requirements
│   └── Dockerfile                # Backend containerization
├── frontend/
│   ├── app/
│   │   ├── layout.tsx            # Next layout metadata
│   │   ├── globals.css           # Global typography & scrollbars
│   │   └── page.tsx              # Zinc aesthetic workspace
│   ├── tailwind.config.js        # High data-density colors
│   ├── package.json              # Frontend libraries
│   └── Dockerfile                # Frontend containerization
├── k8s/
│   └── kubernetes-manifest.yaml  # Statefulsets & deployments
├── sample_data/
│   ├── customers.csv             # Demographic records
│   ├── transactions.csv          # Purchase item listings
│   └── subscriptions.csv         # Recurring costs & churn indexes
├── docker-compose.yml            # Local Postgres, Qdrant, Neo4j, Redis orchestrator
├── test_pipeline.py              # Automated e2e integration diagnostic suite
└── README.md                     # Technical Documentation
```

---

## Quick Start Guide

### 1. Zero-Dependency Local Diagnostic Run
You can execute the entire system (loading files, cleaning columns, mapping foreign keys, Apriori/FP-Growth, fitting ML churn forests, prompt sanitizing, and token logging) offline immediately with **zero configuration** using the diagnostic runner:

```bash
cd backend
pip install -r requirements.txt
cd ..
python test_pipeline.py
```

This runs the system inside **Local-First Mode**, generating a local SQLite database (`test_metadata.db`), vector index (`vector_store.json`), and NetworkX graph structure (`graph.json`).

### 2. Standard Local Run (FastAPI + NextJS)

**Start Backend Gateway**:
```bash
cd backend
uvicorn app.main:app --reload --port 8000
```
*The API Gateway will initiate automatic SQLite migrations and start listening on port 8000.*

**Start NextJS Dashboard**:
```bash
cd frontend
npm install
npm run dev
```
*Open [http://localhost:3000](http://localhost:3000) inside your browser. Drag, drop, upload CSV datasets, and run relationship mining instantly.*

---

## Production Enterprise Scaling

To scale to production using PostgreSQL, Qdrant, and Neo4j, flip the environment configurations in your deployment files or `.env` parameters:

```env
DATABASE_URL=postgresql://admin:supersecurepassword@postgres:5432/metadata
REDIS_URL=redis://redis:6379/0
CELERY_ENABLED=true
QDRANT_ENABLED=true
QDRANT_HOST=qdrant
QDRANT_PORT=6333
NEO4J_ENABLED=true
NEO4J_URI=bolt://neo4j:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=supersecuregraphpassword
```

### Docker Compose Cluster
To spin up the entire cluster (FastAPI, Redis cache, Celery task processor, PostgreSQL, Qdrant vector store, Neo4j graph DB, and NextJS UI Dashboard) concurrently:

```bash
docker-compose up --build
```

### Kubernetes Orchestration
To deploy the microservices within a load-balanced, high-availability Kubernetes cluster:

```bash
kubectl apply -f k8s/kubernetes-manifest.yaml
```
