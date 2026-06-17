import os
import pandas as pd
import numpy as np

os.makedirs("backend/data/samples", exist_ok=True)

# 1. Customers
np.random.seed(42)
n = 200
customer_ids = [f"C{str(i).zfill(3)}" for i in range(n)]
ages = np.random.randint(18, 70, n)
locations = np.random.choice(["NY", "SF", "CHI", "MIA", "AUS"], n)
ltv = np.random.normal(500, 150, n).round(2)

df_cust = pd.DataFrame({
    "customer_id": customer_ids,
    "age": ages,
    "location": locations,
    "lifetime_value": ltv
})
df_cust.to_csv("backend/data/samples/customers.csv", index=False)

# 2. Transactions
t_ids = [f"T{str(i).zfill(4)}" for i in range(400)]
t_custs = np.random.choice(customer_ids, 400)
products = ["Smartphone", "Laptop", "Wireless Headphones", "USB-C Charger", "Screen Protector"]
t_prods = np.random.choice(products, 400, p=[0.1, 0.05, 0.3, 0.4, 0.15])
amounts = np.random.uniform(10, 1000, 400).round(2)

df_trans = pd.DataFrame({
    "transaction_id": t_ids,
    "customer_id": t_custs,
    "product_name": t_prods,
    "amount_usd": amounts
})
df_trans.to_csv("backend/data/samples/transactions.csv", index=False)

# 3. Subscriptions (Churn)
sub_custs = np.random.choice(customer_ids, 200, replace=False)
contracts = np.random.choice(["Month-to-month", "One-year", "Two-year"], 200, p=[0.5, 0.3, 0.2])
charges = np.random.uniform(20, 120, 200).round(2)
tech_support = np.random.choice(["Yes", "No"], 200)

# Simulate higher churn for month-to-month and no tech support
churn_prob = []
for c, ts in zip(contracts, tech_support):
    prob = 0.1
    if c == "Month-to-month": prob += 0.4
    if ts == "No": prob += 0.2
    churn_prob.append(prob)

churns = [np.random.choice(["Yes", "No"], p=[min(p, 1.0), 1 - min(p, 1.0)]) for p in churn_prob]

df_sub = pd.DataFrame({
    "customer_id": sub_custs,
    "contract": contracts,
    "monthly_charges": charges,
    "tech_support": tech_support,
    "churn": churns
})
df_sub.to_csv("backend/data/samples/subscriptions.csv", index=False)

print("Generated customers.csv, transactions.csv, subscriptions.csv in backend/data/samples/")
