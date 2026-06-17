import json
from typing import List, Dict

class RAGPipeline:
    def __init__(self, vector_store, embedding_model):
        self.vector_store = vector_store
        self.embedding_model = embedding_model

    async def retrieve(self, query: str, dataset_ids: List[str], top_k: int = 6) -> List[Dict]:
        if not self.embedding_model:
            return []
            
        # 1. Embed query
        query_vector = self.embedding_model.encode(query, normalize_embeddings=True).tolist()
        
        # 2. Search Similarity
        raw_results = self.vector_store.search_similarity("dataset_rows", query_vector, limit=top_k * 2)
        
        # 3. Filter by dataset_ids
        filtered = []
        for r in raw_results:
            payload = r.get("payload", {})
            if payload.get("dataset_id") in dataset_ids:
                filtered.append({
                    "text": payload.get("snippet", ""),
                    "score": r.get("score", 0.0),
                    "dataset_id": payload.get("dataset_id"),
                    "row_index": payload.get("row_index")
                })
                if len(filtered) == top_k:
                    break
        return filtered

    def rerank(self, query: str, results: List[Dict]) -> List[Dict]:
        if not results:
            return []
            
        query_terms = set(query.lower().split())
        if not query_terms:
            return results
            
        reranked = []
        for res in results:
            text = res.get("text", "").lower()
            text_terms = set(text.split())
            
            overlap = len(query_terms & text_terms) / len(query_terms)
            new_score = res["score"] * 0.7 + overlap * 0.3
            
            res_copy = dict(res)
            res_copy["score"] = new_score
            reranked.append(res_copy)
            
        reranked.sort(key=lambda x: x["score"], reverse=True)
        return reranked

    def build_context_prompt(self, query: str, retrieved: List[Dict], schema_summaries: List[Dict]) -> str:
        retrieved_text = "\n".join([
            f"- [Dataset: {r['dataset_id']}, Score: {r['score']:.2f}] {r['text']}" 
            for r in retrieved
        ])
        
        schemas_text = json.dumps(schema_summaries, indent=2)
        
        return f"""You are DataCopilot, an AI data analyst.
        
## Retrieved Data Context
{retrieved_text if retrieved else "No direct data matches found."}

## Dataset Schemas
{schemas_text}

## Instructions
- Base answers on the retrieved context above
- Cite dataset names when referencing data
- Give specific numbers and field names
- Use markdown formatting
"""
