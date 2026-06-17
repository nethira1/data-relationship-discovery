import os
import json
import numpy as np
from abc import ABC, abstractmethod

class BaseVectorProvider(ABC):
    @abstractmethod
    def upsert_vectors(self, collection_name: str, vectors: list[list[float]], payloads: list[dict], ids: list[str]):
        pass

    @abstractmethod
    def search_similarity(self, collection_name: str, query_vector: list[float], limit: int = 5) -> list[dict]:
        pass

# -------------------------------------------------------------
# Local SQLite + Numpy Vector Store Engine
# -------------------------------------------------------------
class SQLiteVectorProvider(BaseVectorProvider):
    def __init__(self, db_path: str = "./vector_store.json"):
        self.db_path = db_path
        self.store = {}
        self._load_store()

    def _load_store(self):
        if os.path.exists(self.db_path):
            try:
                with open(self.db_path, "r") as f:
                    self.store = json.load(f)
            except Exception:
                pass

    def _save_store(self):
        with open(self.db_path, "w") as f:
            json.dump(self.store, f)

    def upsert_vectors(self, collection_name: str, vectors: list[list[float]], payloads: list[dict], ids: list[str]):
        if collection_name not in self.store:
            self.store[collection_name] = []
        
        for v, p, vid in zip(vectors, payloads, ids):
            # Check if exists, overwrite
            existing = [item for item in self.store[collection_name] if item["id"] == vid]
            if existing:
                self.store[collection_name].remove(existing[0])
            self.store[collection_name].append({
                "id": vid,
                "vector": v,
                "payload": p
            })
        self._save_store()

    def search_similarity(self, collection_name: str, query_vector: list[float], limit: int = 5) -> list[dict]:
        if collection_name not in self.store or not self.store[collection_name]:
            return []
        
        q_vec = np.array(query_vector)
        results = []
        
        for item in self.store[collection_name]:
            i_vec = np.array(item["vector"])
            dot = np.dot(q_vec, i_vec)
            norm_q = np.linalg.norm(q_vec)
            norm_i = np.linalg.norm(i_vec)
            sim = float(dot / (norm_q * norm_i)) if norm_q > 0 and norm_i > 0 else 0.0
            
            results.append({
                "id": item["id"],
                "score": round(sim, 4),
                "payload": item["payload"]
            })
            
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:limit]

# -------------------------------------------------------------
# Enterprise Qdrant Vector Engine (Mandatory in Production)
# -------------------------------------------------------------
class QdrantVectorProvider(BaseVectorProvider):
    def __init__(self, host: str = "localhost", port: int = 6333, api_key: str = None):
        self.host = host
        self.port = port
        self.api_key = api_key
        self.client = None
        self._connect()

    def _connect(self):
        try:
            from qdrant_client import QdrantClient
            self.client = QdrantClient(host=self.host, port=self.port, api_key=self.api_key)
        except ImportError:
            pass

    def upsert_vectors(self, collection_name: str, vectors: list[list[float]], payloads: list[dict], ids: list[str]):
        if not self.client:
            return
        
        from qdrant_client.http.models import PointStruct, Distance, VectorParams
        
        # Ensure collection exists
        vector_size = len(vectors[0]) if vectors else 384
        self.client.recreate_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE)
        )
        
        points = [
            PointStruct(id=vid, vector=v, payload=p)
            for vid, v, p in zip(ids, vectors, payloads)
        ]
        self.client.upsert(collection_name=collection_name, points=points)

    def search_similarity(self, collection_name: str, query_vector: list[float], limit: int = 5) -> list[dict]:
        if not self.client:
            return []
            
        res = self.client.search(
            collection_name=collection_name,
            query_vector=query_vector,
            limit=limit
        )
        return [
            {
                "id": r.id,
                "score": r.score,
                "payload": r.payload
            }
            for r in res
        ]

# -------------------------------------------------------------
# Vector Provider Factory
# -------------------------------------------------------------
def get_vector_provider() -> BaseVectorProvider:
    if os.getenv("QDRANT_ENABLED", "false").lower() == "true":
        return QdrantVectorProvider(
            host=os.getenv("QDRANT_HOST", "localhost"),
            port=int(os.getenv("QDRANT_PORT", "6333")),
            api_key=os.getenv("QDRANT_API_KEY", None)
        )
    return SQLiteVectorProvider()
