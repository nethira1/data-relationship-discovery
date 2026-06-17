import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler

class AdvancedAnalyticsService:
    @staticmethod
    def calculate_correlations(df: pd.DataFrame) -> dict:
        """
        Computes numeric Pearson correlation matrix across numerical columns.
        """
        num_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        if len(num_cols) < 2:
            return {"columns": [], "matrix": []}
            
        corr_matrix = df[num_cols].corr().fillna(0.0).values.tolist()
        return {
            "columns": num_cols,
            "matrix": [[round(val, 4) for val in row] for row in corr_matrix]
        }

    @staticmethod
    def segment_customers(df: pd.DataFrame, num_clusters: int = 3) -> dict:
        """
        Groups numeric values (e.g. age, income) into high-value cohorts using Scikit-Learn KMeans.
        """
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        # Drop IDs if numerical
        numeric_cols = [c for c in numeric_cols if "id" not in c.lower() and "key" not in c.lower()]
        
        if len(numeric_cols) < 2 or len(df) < num_clusters:
            return {"status": "FAILED", "reason": "Insufficient numeric columns or dataset rows."}
            
        df_sub = df[numeric_cols].dropna()
        if df_sub.empty:
            return {"status": "FAILED", "reason": "Zero records after dropping null values."}

        scaler = StandardScaler()
        scaled_data = scaler.fit_transform(df_sub)
        
        kmeans = KMeans(n_clusters=num_clusters, random_state=42, n_init="auto")
        clusters = kmeans.fit_predict(scaled_data)
        
        df_sub["cluster"] = clusters
        
        cluster_summaries = []
        for i in range(num_clusters):
            c_df = df_sub[df_sub["cluster"] == i]
            summary = {
                "cluster_id": i,
                "record_count": len(c_df),
                "means": {col: round(float(c_df[col].mean()), 2) for col in numeric_cols}
            }
            cluster_summaries.append(summary)
            
        return {
            "status": "SUCCESS",
            "columns": numeric_cols,
            "clusters": cluster_summaries
        }

    @staticmethod
    def predict_churn(customers_df: pd.DataFrame, subscriptions_df: pd.DataFrame = None) -> dict:
        """
        Builds a real Scikit-learn RandomForestClassifier to predict churn probability 
        based on demographics (age, income) and subscription cost parameters.
        """
        if subscriptions_df is not None:
            # Align on customer_id key
            c_id_cols1 = [col for col in customers_df.columns if "customer" in col.lower() and "id" in col.lower()]
            c_id_cols2 = [col for col in subscriptions_df.columns if "customer" in col.lower() and "id" in col.lower()]
            
            if not c_id_cols1 or not c_id_cols2:
                return {"status": "FAILED", "reason": "Could not align tables. 'customer_id' key missing."}
                
            key1, key2 = c_id_cols1[0], c_id_cols2[0]
            
            # Merge
            merged = pd.merge(customers_df, subscriptions_df, left_on=key1, right_on=key2)
        else:
            merged = customers_df
            key1 = [col for col in customers_df.columns if "id" in col.lower()]
            key1 = key1[0] if key1 else customers_df.columns[0]

        if len(merged) < 5:
            return {"status": "FAILED", "reason": "Insufficient overlapping records after merging."}
            
        # Target column: check for churned, churn, or status
        target_cols = [c for c in merged.columns if "churn" in c.lower()]
        if not target_cols:
            return {"status": "FAILED", "reason": "No 'churned' target column found in dataset."}
            
        target = target_cols[0]
        
        # Features
        feature_candidates = ["age", "income", "monthly_cost", "monthly", "amount", "charge", "tenure"]
        features = [c for c in merged.columns if any(f in c.lower() for f in feature_candidates)]
        
        if not features:
            # Fallback to all numeric columns if named features aren't found
            features = merged.select_dtypes(include=[np.number]).columns.tolist()
            features = [c for c in features if c != target and "id" not in c.lower()]
            
        if not features:
            return {"status": "FAILED", "reason": "No numerical feature candidates found."}
            
        df_ml = merged[features + [target]].dropna()
        if len(df_ml) < 5:
            return {"status": "FAILED", "reason": "Zero records after dropnull on ML features."}
            
        X = df_ml[features]
        # Convert target to int (handle categorical Yes/No if needed)
        if df_ml[target].dtype == 'object' or df_ml[target].dtype.name == 'category':
            y = (df_ml[target].str.lower() == 'yes').astype(int)
        else:
            y = df_ml[target].astype(int)
        
        # Build Forest Model
        rf = RandomForestClassifier(n_estimators=10, random_state=42)
        rf.fit(X, y)
        
        # Extract feature importances
        importances = rf.feature_importances_
        feature_importance_list = [
            {"feature": f, "importance": round(float(imp), 4)}
            for f, imp in zip(features, importances)
        ]
        feature_importance_list.sort(key=lambda x: x["importance"], reverse=True)
        
        # Mock risk prediction for the first few customers
        risk_predictions = []
        for idx, row in merged.head(5).iterrows():
            features_vec = row[features].values.reshape(1, -1)
            # Handle float conversions
            clean_vec = np.nan_to_num(features_vec).astype(float)
            prob = rf.predict_proba(clean_vec)[0][1] # Probability of churn class '1'
            risk_predictions.append({
                "customer_id": str(row[key1]),
                "churn_risk_probability": round(float(prob), 4),
                "risk_tier": "HIGH" if prob > 0.6 else ("MEDIUM" if prob > 0.3 else "LOW")
            })
            
        return {
            "status": "SUCCESS",
            "feature_importance": feature_importance_list,
            "sample_risk_scores": risk_predictions,
            "algorithm": "RandomForestClassifier (10-estimators)"
        }
