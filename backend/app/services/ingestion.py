import os
import json
import pandas as pd
import numpy as np
from datetime import datetime

# -------------------------------------------------------------
# Security & Upload Validation
# -------------------------------------------------------------
ALLOWED_MIMETYPES = {
    "text/csv": "csv",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/json": "json",
    "application/x-parquet": "parquet",
    "application/octet-stream": "parquet" # Parquet falls here sometimes
}
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB

def validate_uploaded_file(file_name: str, file_size: int, content_type: str):
    """
    Validates file upload characteristics to secure against injection, 
    oversized packets, or malicious file structures.
    """
    if file_size > MAX_FILE_SIZE_BYTES:
        raise ValueError(f"File size exceeds secure boundary of {MAX_FILE_SIZE_BYTES / (1024*1024)}MB.")
    
    # Clean file name from directory traversals
    base_name = os.path.basename(file_name)
    if base_name != file_name:
        raise ValueError("Invalid file structure. Directory traversals detected.")
        
    ext = os.path.splitext(file_name)[1].lower().strip(".")
    return ext

# -------------------------------------------------------------
# Pure Python Levenshtein Similarity Generator
# -------------------------------------------------------------
def get_levenshtein_similarity(s1: str, s2: str) -> float:
    """Computes a normalized Levenshtein similarity score [0.0 - 1.0]."""
    s1, s2 = s1.lower().strip(), s2.lower().strip()
    if s1 == s2:
        return 1.0
    if not s1 or not s2:
        return 0.0
        
    m, n = len(s1), len(s2)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1):
        dp[i][0] = i
    for j in range(n + 1):
        dp[0][j] = j
        
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            if s1[i-1] == s2[j-1]:
                dp[i][j] = dp[i-1][j-1]
            else:
                dp[i][j] = min(dp[i-1][j] + 1, dp[i][j-1] + 1, dp[i-1][j-1] + 1)
                
    max_len = max(m, n)
    return 1.0 - (dp[m][n] / max_len)

# -------------------------------------------------------------
# Ingestion & Schema Profiling Service
# -------------------------------------------------------------
class IngestionEngine:
    @staticmethod
    def load_dataset_to_dataframe(file_path: str, ext: str) -> pd.DataFrame:
        """Loads a supported dataset into a Pandas DataFrame."""
        if ext == "csv":
            return pd.read_csv(file_path)
        elif ext in ["xlsx", "xls"]:
            return pd.read_excel(file_path)
        elif ext == "json":
            return pd.read_json(file_path)
        elif ext in ["parquet", "pq"]:
            return pd.read_parquet(file_path)
        else:
            raise ValueError(f"Unsupported format extensions: {ext}")

    @staticmethod
    def profile_schema(df: pd.DataFrame) -> dict:
        """
        Scans columns, profiles types, missing values, and distribution statistics.
        Returns a serializable dictionary representing the dataset schema profile.
        """
        profile = {}
        for col in df.columns:
            series = df[col]
            null_count = int(series.isnull().sum())
            row_count = len(series)
            null_percentage = (null_count / row_count) * 100 if row_count > 0 else 0
            
            # Infer column types
            inferred_type = "string"
            if pd.api.types.is_numeric_dtype(series):
                # Check if it looks like an ID
                if series.nunique() == row_count and ("id" in col.lower() or "key" in col.lower()):
                    inferred_type = "id"
                elif pd.api.types.is_integer_dtype(series):
                    inferred_type = "integer"
                else:
                    inferred_type = "float"
            elif pd.api.types.is_datetime64_any_dtype(series):
                inferred_type = "datetime"
            else:
                # Try parsing as datetime
                try:
                    parsed_dates = pd.to_datetime(series.dropna().head(100), errors="raise")
                    inferred_type = "datetime"
                except (ValueError, TypeError):
                    # Check if it looks like customer_id, product_id, transaction_id
                    lower_col = col.lower()
                    if "id" in lower_col or "key" in lower_col:
                        inferred_type = "id"
                    elif series.nunique() < 15:
                        inferred_type = "category"
                    else:
                        inferred_type = "string"
            
            # Formulate stats
            stats = {
                "null_count": null_count,
                "null_percentage": round(null_percentage, 2),
                "unique_count": int(series.nunique()),
                "inferred_type": inferred_type
            }
            
            if inferred_type in ["integer", "float"]:
                stats["min"] = float(series.min()) if not series.dropna().empty else None
                stats["max"] = float(series.max()) if not series.dropna().empty else None
                stats["mean"] = float(series.mean()) if not series.dropna().empty else None
                stats["median"] = float(series.median()) if not series.dropna().empty else None
                
            profile[col] = stats
            
        return profile

    @staticmethod
    def clean_and_impute(df: pd.DataFrame, schema_profile: dict) -> tuple[pd.DataFrame, list]:
        """
        Cleans data anomalies:
        - Automatically imputes numerical null values using median.
        - Fills categorical/string nulls with mode or 'UNKNOWN'.
        - Standardizes datetime representations.
        Returns the cleaned DataFrame and a lineage log of actions.
        """
        lineage = []
        df_cleaned = df.copy()
        
        for col, meta in schema_profile.items():
            null_count = meta["null_count"]
            inferred_type = meta["inferred_type"]
            
            if null_count > 0:
                if inferred_type in ["integer", "float"]:
                    median_val = df_cleaned[col].median()
                    if pd.isna(median_val):
                        median_val = 0
                    df_cleaned[col] = df_cleaned[col].fillna(median_val)
                    lineage.append({
                        "timestamp": datetime.utcnow().isoformat(),
                        "action": "IMPUTE_MEDIAN",
                        "column": col,
                        "value": float(median_val),
                        "reason": f"Filled {null_count} missing values with column median."
                    })
                elif inferred_type == "category":
                    mode_series = df_cleaned[col].mode()
                    mode_val = mode_series.iloc[0] if not mode_series.empty else "UNKNOWN"
                    df_cleaned[col] = df_cleaned[col].fillna(mode_val)
                    lineage.append({
                        "timestamp": datetime.utcnow().isoformat(),
                        "action": "IMPUTE_MODE",
                        "column": col,
                        "value": str(mode_val),
                        "reason": f"Filled {null_count} missing values with column mode."
                    })
                else:
                    df_cleaned[col] = df_cleaned[col].fillna("UNKNOWN")
                    lineage.append({
                        "timestamp": datetime.utcnow().isoformat(),
                        "action": "IMPUTE_DEFAULT",
                        "column": col,
                        "value": "UNKNOWN",
                        "reason": f"Filled {null_count} missing string fields with 'UNKNOWN'."
                    })
            
            # Standardize date representations
            if inferred_type == "datetime":
                try:
                    df_cleaned[col] = pd.to_datetime(df_cleaned[col], errors="coerce")
                    # Fill failed dates with base datetime if necessary
                    df_cleaned[col] = df_cleaned[col].fillna(pd.Timestamp("1970-01-01"))
                    lineage.append({
                        "timestamp": datetime.utcnow().isoformat(),
                        "action": "STANDARDIZE_DATETIME",
                        "column": col,
                        "reason": "Standardized all date strings to standard ISO datetime formats."
                    })
                except Exception as e:
                    pass
                    
        return df_cleaned, lineage

    @staticmethod
    def fuzzy_match_headers(schema_p1: dict, schema_p2: dict, threshold: float = 0.75) -> list:
        """
        Performs fuzzy matching across two dataset schema profiles 
        to identify probable key overlays or semantic linkages.
        """
        matches = []
        for col1, meta1 in schema_p1.items():
            for col2, meta2 in schema_p2.items():
                # Prefer matching keys with semantic proximity or ID types
                if meta1["inferred_type"] == "id" or meta2["inferred_type"] == "id" or "id" in col1.lower() or "id" in col2.lower():
                    sim = get_levenshtein_similarity(col1, col2)
                    if sim >= threshold:
                        matches.append({
                            "source_column": col1,
                            "target_column": col2,
                            "confidence": round(sim, 3),
                            "reason": f"Fuzzy matched ID headers with similarity score {round(sim, 2)}."
                        })
        return matches
