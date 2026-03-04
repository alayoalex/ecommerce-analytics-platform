"""
E-Commerce Analytics Dashboard — Main entry point.

Multipage Streamlit app that reads from Gold Iceberg tables and PostgreSQL.
"""

import os

import streamlit as st

st.set_page_config(
    page_title="E-Commerce Analytics",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Shared connection config
POSTGRES_URL = os.getenv("POSTGRES_URL", "postgresql://ecommerce:ecommerce@localhost:5432/ecommerce")
NESSIE_URI = os.getenv("NESSIE_URI", "http://localhost:19120/api/v1")
S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://localhost:9000")

st.sidebar.title("📊 Analytics")
st.sidebar.markdown("---")
st.sidebar.info(
    "Navigate using the pages above.\n\n"
    "Data source: **Gold Iceberg tables** (Nessie/MinIO)\n\n"
    "Fallback: PostgreSQL (when Gold layer is not yet populated)"
)

st.title("E-Commerce Analytics Platform")
st.markdown(
    """
    Welcome to the analytics dashboard. Use the sidebar to navigate:

    - **Sales Overview** — Revenue trends, AOV, top products
    - **Conversion Funnel** — View → Cart → Purchase drop-off rates
    - **Inventory Health** — Stock levels, turnover rates, restock alerts
    - **Customer Cohorts** — Retention curves and lifetime value analysis

    ### Architecture
    ```
    React Frontend → FastAPI → PostgreSQL
                                   ↓ (CDC)
                         Kafka → MinIO (S3)
                                   ↓
                         Spark Medallion (Raw→Bronze→Silver→Gold)
                                   ↓
                         This Dashboard (Streamlit)
    ```
    """
)
