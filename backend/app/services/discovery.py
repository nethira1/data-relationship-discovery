import math
import numpy as np
import pandas as pd
from collections import defaultdict
from app.services.ingestion import get_levenshtein_similarity

# -------------------------------------------------------------
# Pure Python Apriori Association Rule Miner
# -------------------------------------------------------------
def run_apriori(transactions: list[list[str]], min_support: float = 0.1, min_confidence: float = 0.3) -> list[dict]:
    """
    Computes association rules using a pure Python Apriori implementation.
    Returns a list of discovered rules with Support, Confidence, and Lift.
    """
    total_trans = len(transactions)
    if total_trans == 0:
        return []

    # Count item supports
    item_counts = defaultdict(int)
    for t in transactions:
        for item in set(t):
            item_counts[item] += 1

    # Filter frequent items
    frequent_items = {item: count / total_trans for item, count in item_counts.items() if (count / total_trans) >= min_support}
    
    # Generate 2-itemsets
    pair_counts = defaultdict(int)
    for t in transactions:
        t_set = list(set(t))
        for i in range(len(t_set)):
            for j in range(i + 1, len(t_set)):
                it1, it2 = t_set[i], t_set[j]
                if it1 in frequent_items and it2 in frequent_items:
                    pair_counts[tuple(sorted([it1, it2]))] += 1

    rules = []
    for pair, count in pair_counts.items():
        pair_support = count / total_trans
        if pair_support >= min_support:
            item1, item2 = pair
            supp1 = frequent_items[item1]
            supp2 = frequent_items[item2]

            # Rule 1: item1 -> item2
            conf1 = pair_support / supp1
            if conf1 >= min_confidence:
                lift1 = conf1 / supp2
                rules.append({
                    "antecedent": item1,
                    "consequent": item2,
                    "support": round(pair_support, 4),
                    "confidence": round(conf1, 4),
                    "lift": round(lift1, 4),
                    "algorithm": "Apriori"
                })

            # Rule 2: item2 -> item1
            conf2 = pair_support / supp2
            if conf2 >= min_confidence:
                lift2 = conf2 / supp1
                rules.append({
                    "antecedent": item2,
                    "consequent": item1,
                    "support": round(pair_support, 4),
                    "confidence": round(conf2, 4),
                    "lift": round(lift2, 4),
                    "algorithm": "Apriori"
                })

    return sorted(rules, key=lambda x: x["lift"], reverse=True)

# -------------------------------------------------------------
# Pure Python FP-Growth frequent itemset mining
# -------------------------------------------------------------
class FPTreeNode:
    def __init__(self, item, count, parent):
        self.item = item
        self.count = count
        self.parent = parent
        self.children = {}
        self.next_node = None

def build_fp_tree(transactions: list[list[str]], min_support_count: int) -> tuple[FPTreeNode, dict]:
    """Builds the FP-Tree from a list of transactions."""
    header_table = defaultdict(int)
    for trans in transactions:
        for item in trans:
            header_table[item] += transactions[trans]

    # Filter non-frequent items
    header_table = {k: v for k, v in header_table.items() if v >= min_support_count}
    if len(header_table) == 0:
        return None, None

    # Map header links to Node lists
    linked_header = {k: [v, None] for k, v in header_table.items()} # {item: [count, headNode]}

    root = FPTreeNode(None, 1, None)
    for trans, count in transactions.items():
        # Sort items in transaction by global support frequency
        sorted_trans = [item for item in trans if item in header_table]
        sorted_trans.sort(key=lambda x: linked_header[x][0], reverse=True)
        if len(sorted_trans) > 0:
            insert_fp_tree(sorted_trans, root, linked_header, count)

    return root, linked_header

def insert_fp_tree(items: list[str], node: FPTreeNode, header_table: dict, count: int):
    """Inserts a frequent path into the FP-Tree."""
    first = items[0]
    if first in node.children:
        node.children[first].count += count
    else:
        new_child = FPTreeNode(first, count, node)
        node.children[first] = new_child
        
        # Link to the header chain
        if header_table[first][1] is None:
            header_table[first][1] = new_child
        else:
            curr = header_table[first][1]
            while curr.next_node is not None:
                curr = curr.next_node
            curr.next_node = new_child

    if len(items) > 1:
        insert_fp_tree(items[1:], node.children[first], header_table, count)

def ascend_fp_tree(node: FPTreeNode, prefix_path: list):
    """Ascends a branch to find prefix path for conditional database."""
    if node.parent is not None and node.parent.item is not None:
        prefix_path.append(node.parent.item)
        ascend_fp_tree(node.parent, prefix_path)

def find_conditional_patterns(item: str, header_table_node: FPTreeNode) -> dict:
    """Finds conditional pattern base paths."""
    cond_patterns = {}
    curr = header_table_node
    while curr is not None:
        prefix_path = []
        ascend_fp_tree(curr, prefix_path)
        if len(prefix_path) > 0:
            cond_patterns[tuple(prefix_path)] = curr.count
        curr = curr.next_node
    return cond_patterns

def mine_fp_tree(header_table: dict, min_support_count: int, prefix: set, frequent_itemsets: dict):
    """Recursively mines frequent itemsets from the FP-Tree."""
    # Sort header items ascending by count
    sorted_items = [item for item, _ in sorted(header_table.items(), key=lambda x: x[1][0])]
    
    for item in sorted_items:
        new_prefix = prefix.copy()
        new_prefix.add(item)
        frequent_itemsets[tuple(sorted(new_prefix))] = header_table[item][0]
        
        # Build conditional pattern base
        cond_pattern_base = find_conditional_patterns(item, header_table[item][1])
        cond_tree, cond_header = build_fp_tree(cond_pattern_base, min_support_count)
        
        if cond_header is not None:
            mine_fp_tree(cond_header, min_support_count, new_prefix, frequent_itemsets)

def run_fpgrowth(transactions: list[list[str]], min_support: float = 0.1, min_confidence: float = 0.3) -> list[dict]:
    """
    Executes frequent pattern growth association mining.
    Highly efficient for enterprise data compared to Apriori.
    """
    total_trans = len(transactions)
    if total_trans == 0:
        return []
    
    # Format transactions for FP-Growth
    formatted_trans = defaultdict(int)
    for t in transactions:
        formatted_trans[tuple(sorted(set(t)))] += 1

    min_support_count = max(1, math.ceil(min_support * total_trans))
    root, header_table = build_fp_tree(formatted_trans, min_support_count)
    
    if header_table is None:
        return []

    frequent_itemsets = {}
    mine_fp_tree(header_table, min_support_count, set(), frequent_itemsets)

    # Generate association rules
    rules = []
    # Calculate support of individual itemsets
    supports = {k: v / total_trans for k, v in frequent_itemsets.items()}
    
    for itemset, supp in supports.items():
        if len(itemset) == 2:
            # itemset is (A, B)
            it1, it2 = itemset
            
            # Rule: it1 -> it2
            supp1 = supports.get((it1,), 0.0)
            if supp1 > 0:
                conf = supp / supp1
                if conf >= min_confidence:
                    supp2 = supports.get((it2,), 0.0)
                    lift = conf / supp2 if supp2 > 0 else 0
                    rules.append({
                        "antecedent": it1,
                        "consequent": it2,
                        "support": round(supp, 4),
                        "confidence": round(conf, 4),
                        "lift": round(lift, 4),
                        "algorithm": "FP-Growth"
                    })

            # Rule: it2 -> it1
            supp2 = supports.get((it2,), 0.0)
            if supp2 > 0:
                conf = supp / supp2
                if conf >= min_confidence:
                    supp1 = supports.get((it1,), 0.0)
                    lift = conf / supp1 if supp1 > 0 else 0
                    rules.append({
                        "antecedent": it2,
                        "consequent": it1,
                        "support": round(supp, 4),
                        "confidence": round(conf, 4),
                        "lift": round(lift, 4),
                        "algorithm": "FP-Growth"
                    })

    return sorted(rules, key=lambda x: x["lift"], reverse=True)

# -------------------------------------------------------------
# Matrix Cosine Similarity Engine
# -------------------------------------------------------------
def get_cosine_similarity(v1: np.ndarray, v2: np.ndarray) -> float:
    """Computes basic cosine distance between two floating matrices."""
    dot = np.dot(v1, v2)
    norm1 = np.linalg.norm(v1)
    norm2 = np.linalg.norm(v2)
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return float(dot / (norm1 * norm2))

# -------------------------------------------------------------
# Relationship Discovery Hub Orchestrator
# -------------------------------------------------------------
class RelationshipDiscoveryEngine:
    @staticmethod
    def discover_direct_relationships(df_dict: dict[str, pd.DataFrame]) -> list[dict]:
        """
        Scans schemas, checks identical elements, and discovers exact direct
        foreign key connections based on data match percentage.
        """
        relations = []
        # Pairwise datasets
        datasets = list(df_dict.keys())
        for i in range(len(datasets)):
            for j in range(i + 1, len(datasets)):
                d1, d2 = datasets[i], datasets[j]
                df1, df2 = df_dict[d1], df_dict[d2]
                
                # Check overlapping headers
                for col1 in df1.columns:
                    for col2 in df2.columns:
                        # If columns look similar (e.g. customer_id in both)
                        score = get_levenshtein_similarity(col1, col2)
                        if score > 0.85:
                            # Verify content overlaps
                            set1 = set(df1[col1].dropna().head(1000).astype(str))
                            set2 = set(df2[col2].dropna().head(1000).astype(str))
                            if not set1 or not set2:
                                continue
                            
                            intersection = set1.intersection(set2)
                            union = set1.union(set2)
                            overlap_ratio = len(intersection) / len(set1) if len(set1) > 0 else 0
                            
                            if overlap_ratio > 0.3:  # Good overlap represents connection
                                relations.append({
                                    "source_dataset_id": d1,
                                    "target_dataset_id": d2,
                                    "relationship_type": "DIRECT_FK",
                                    "source_column": col1,
                                    "target_column": col2,
                                    "confidence_score": round(overlap_ratio * 0.7 + score * 0.3, 3),
                                    "details": {
                                        "jaccard_similarity": round(len(intersection) / len(union), 3),
                                        "overlap_count": len(intersection),
                                        "provenance": "Exact and fuzzy column intersection analysis"
                                    }
                                })
        return relations

    @staticmethod
    def discover_behavioral_associations(df_dict: dict[str, pd.DataFrame]) -> list[dict]:
        """
        Discovers implicit purchase rules using Apriori and FP-Growth on transactional arrays.
        """
        all_rules = []
        for name, df in df_dict.items():
            # Check if there is an item/transaction field
            item_cols = [c for c in df.columns if "item" in c.lower() or "product" in c.lower()]
            if not item_cols:
                continue
            
            target_col = item_cols[0]
            # Convert to transactional lists
            transactions = []
            for val in df[target_col].dropna().astype(str):
                # Handle comma splits
                if "," in val:
                    transactions.append([i.strip() for i in val.split(",")])
                else:
                    transactions.append([val.strip()])
                    
            if len(transactions) < 5:
                continue
                
            # Run Apriori
            apri_rules = run_apriori(transactions, min_support=0.1, min_confidence=0.3)
            # Run FP-Growth
            fp_rules = run_fpgrowth(transactions, min_support=0.1, min_confidence=0.3)
            
            # Combine
            for r in apri_rules:
                all_rules.append({
                    "source_dataset_id": name,
                    "target_dataset_id": None,
                    "relationship_type": "ASSOCIATION_RULE",
                    "source_column": target_col,
                    "target_column": None,
                    "confidence_score": r["confidence"],
                    "details": {
                        "antecedent": r["antecedent"],
                        "consequent": r["consequent"],
                        "support": r["support"],
                        "lift": r["lift"],
                        "algorithm": "Apriori",
                        "provenance": f"Calculated rule '{r['antecedent']}' -> '{r['consequent']}' via Candidate itemsets."
                    }
                })
            
            for r in fp_rules:
                all_rules.append({
                    "source_dataset_id": name,
                    "target_dataset_id": None,
                    "relationship_type": "ASSOCIATION_RULE",
                    "source_column": target_col,
                    "target_column": None,
                    "confidence_score": r["confidence"],
                    "details": {
                        "antecedent": r["antecedent"],
                        "consequent": r["consequent"],
                        "support": r["support"],
                        "lift": r["lift"],
                        "algorithm": "FP-Growth",
                        "provenance": f"Calculated rule '{r['antecedent']}' -> '{r['consequent']}' via frequent pattern trees."
                    }
                })
                
        return all_rules
