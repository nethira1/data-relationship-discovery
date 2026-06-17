import os
import json
import networkx as nx
from abc import ABC, abstractmethod

class BaseGraphProvider(ABC):
    @abstractmethod
    def add_node(self, node_id: str, label: str, properties: dict):
        pass

    @abstractmethod
    def add_relationship(self, source_id: str, target_id: str, rel_type: str, properties: dict):
        pass

    @abstractmethod
    def find_shortest_path(self, start_id: str, end_id: str) -> list:
        pass

    @abstractmethod
    def get_recommendations(self, node_id: str) -> list[dict]:
        pass

    @abstractmethod
    def export_graph_data(self) -> dict:
        pass

# -------------------------------------------------------------
# Local NetworkX Zero-Dependency Graph Backend
# -------------------------------------------------------------
class NetworkXGraphProvider(BaseGraphProvider):
    def __init__(self, file_path: str = "./graph.json"):
        self.file_path = file_path
        self.graph = nx.MultiDiGraph()
        self._load_from_disk()

    def _load_from_disk(self):
        if os.path.exists(self.file_path):
            try:
                with open(self.file_path, "r") as f:
                    data = json.load(f)
                for node in data.get("nodes", []):
                    self.graph.add_node(node["id"], label=node["label"], **node.get("properties", {}))
                for edge in data.get("edges", []):
                    self.graph.add_edge(edge["source"], edge["target"], key=edge["type"], **edge.get("properties", {}))
            except Exception as e:
                # If reading fails, start fresh
                pass

    def _save_to_disk(self):
        data = {
            "nodes": [{"id": n, "label": d.get("label", "Node"), "properties": {k: v for k, v in d.items() if k != "label"}} 
                      for n, d in self.graph.nodes(data=True)],
            "edges": [{"source": u, "target": v, "type": k, "properties": d} 
                      for u, v, k, d in self.graph.edges(keys=True, data=True)]
        }
        with open(self.file_path, "w") as f:
            json.dump(data, f, indent=2)

    def add_node(self, node_id: str, label: str, properties: dict):
        self.graph.add_node(node_id, label=label, **properties)
        self._save_to_disk()

    def add_relationship(self, source_id: str, target_id: str, rel_type: str, properties: dict):
        # Ensure nodes exist
        if not self.graph.has_node(source_id):
            self.add_node(source_id, "Entity", {})
        if not self.graph.has_node(target_id):
            self.add_node(target_id, "Entity", {})
        self.graph.add_edge(source_id, target_id, key=rel_type, **properties)
        self._save_to_disk()

    def find_shortest_path(self, start_id: str, end_id: str) -> list:
        try:
            return nx.shortest_path(self.graph.to_undirected(), source=start_id, target=end_id)
        except Exception:
            return []

    def get_recommendations(self, node_id: str) -> list[dict]:
        """Simple collaborative filtering based on graph neighbor similarity."""
        if not self.graph.has_node(node_id):
            return []
        
        recommendations = []
        # Find neighbors of target node
        neighbors = set(self.graph.successors(node_id))
        
        # Traverse out to neighbors of neighbors
        for n in neighbors:
            for candidate in self.graph.successors(n):
                if candidate != node_id and candidate not in neighbors:
                    recommendations.append({
                        "recommended_node_id": candidate,
                        "confidence_score": 0.85,
                        "reason": f"Discovered multi-hop path: {node_id} -> {n} -> {candidate}."
                    })
        return recommendations

    def export_graph_data(self) -> dict:
        return {
            "nodes": [{"id": n, "label": d.get("label", "Node"), "properties": {k: v for k, v in d.items() if k != "label"}} 
                      for n, d in self.graph.nodes(data=True)],
            "edges": [{"source": u, "target": v, "type": k, "properties": d} 
                      for u, v, k, d in self.graph.edges(keys=True, data=True)]
        }

# -------------------------------------------------------------
# Enterprise Neo4j Production Graph Backend
# -------------------------------------------------------------
class Neo4jGraphProvider(BaseGraphProvider):
    def __init__(self, uri: str = "bolt://localhost:7687", user: str = "neo4j", password: str = "password"):
        self.uri = uri
        self.user = user
        self.password = password
        self.driver = None
        self._connect()

    def _connect(self):
        try:
            from neo4j import GraphDatabase
            self.driver = GraphDatabase.driver(self.uri, auth=(self.user, self.password))
        except ImportError:
            pass # Driver not installed in local-first fallback mode

    def add_node(self, node_id: str, label: str, properties: dict):
        if not self.driver:
            return
        
        def _tx(tx):
            props_str = ", ".join([f"{k}: ${k}" for k in properties.keys()])
            query = f"MERGE (n:{label} {{id: $node_id}}) ON CREATE SET n += $properties ON MATCH SET n += $properties"
            tx.run(query, node_id=node_id, properties=properties)

        with self.driver.session() as s:
            s.execute_write(_tx)

    def add_relationship(self, source_id: str, target_id: str, rel_type: str, properties: dict):
        if not self.driver:
            return
        
        def _tx(tx):
            query = (
                f"MATCH (a {{id: $source_id}}), (b {{id: $target_id}}) "
                f"MERGE (a)-[r:{rel_type}]->(b) "
                f"SET r += $properties"
            )
            tx.run(query, source_id=source_id, target_id=target_id, properties=properties)

        with self.driver.session() as s:
            s.execute_write(_tx)

    def find_shortest_path(self, start_id: str, end_id: str) -> list:
        if not self.driver:
            return []
        
        def _tx(tx):
            query = (
                "MATCH (start {id: $start_id}), (end {id: $end_id}), "
                "p = shortestPath((start)-[*..10]-(end)) "
                "RETURN [node in nodes(p) | node.id] as path"
            )
            res = tx.run(query, start_id=start_id, end_id=end_id)
            record = res.single()
            return record["path"] if record else []

        with self.driver.session() as s:
            return s.execute_read(_tx)

    def get_recommendations(self, node_id: str) -> list[dict]:
        if not self.driver:
            return []
        
        def _tx(tx):
            # Graph Collaborative filtering: Nodes that share items bought together
            query = (
                "MATCH (u1 {id: $node_id})-[:bought]->(item)<-[:bought]-(u2)-[:bought]->(rec) "
                "WHERE NOT (u1)-[:bought]->(rec) AND u1 <> u2 "
                "RETURN rec.id as recommended_node_id, count(*) as weight"
            )
            res = tx.run(query, node_id=node_id)
            return [{"recommended_node_id": r["recommended_node_id"], 
                     "confidence_score": min(0.99, 0.5 + (r["weight"] * 0.1)),
                     "reason": f"Collaborative graph paths weighting (score weight {r['weight']})."} 
                    for r in res]

        with self.driver.session() as s:
            return s.execute_read(_tx)

    def export_graph_data(self) -> dict:
        if not self.driver:
            return {"nodes": [], "edges": []}
        
        def _tx(tx):
            n_res = tx.run("MATCH (n) RETURN n.id as id, labels(n)[0] as label, properties(n) as properties")
            e_res = tx.run("MATCH (a)-[r]->(b) RETURN a.id as source, b.id as target, type(r) as type, properties(r) as properties")
            return {
                "nodes": [{"id": r["id"], "label": r["label"], "properties": r["properties"]} for r in n_res],
                "edges": [{"source": r["source"], "target": r["target"], "type": r["type"], "properties": r["properties"]} for r in e_res]
            }

        with self.driver.session() as s:
            return s.execute_read(_tx)

# -------------------------------------------------------------
# Graph Factory
# -------------------------------------------------------------
def get_graph_provider() -> BaseGraphProvider:
    if os.getenv("NEO4J_ENABLED", "false").lower() == "true":
        return Neo4jGraphProvider(
            uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
            user=os.getenv("NEO4J_USER", "neo4j"),
            password=os.getenv("NEO4J_PASSWORD", "password")
        )
    return NetworkXGraphProvider()
