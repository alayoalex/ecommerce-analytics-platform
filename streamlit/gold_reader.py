"""
Shared module to read Gold Iceberg tables via PyIceberg + Nessie REST catalog.
Falls back to PostgreSQL if the Gold layer is not yet populated.
"""

import os
from functools import lru_cache

import pandas as pd
import streamlit as st
from pyiceberg.catalog import load_catalog
from sqlalchemy import create_engine

NESSIE_URI = os.getenv("NESSIE_URI", "http://nessie:19120/api/v1")
S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://minio:9000")
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID", "minioadmin")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "minioadmin")
POSTGRES_URL = os.getenv("POSTGRES_URL", "postgresql://ecommerce:ecommerce@postgres:5433/ecommerce")


@lru_cache(maxsize=1)
def get_catalog():
    return load_catalog(
        "nessie",
        **{
            "type": "rest",
            "uri": NESSIE_URI,
            "s3.endpoint": S3_ENDPOINT,
            "s3.access-key-id": AWS_ACCESS_KEY_ID,
            "s3.secret-access-key": AWS_SECRET_ACCESS_KEY,
            "s3.region": "us-east-1",
            "s3.path-style-access": "true",
        },
    )


@lru_cache(maxsize=1)
def get_pg_engine():
    return create_engine(POSTGRES_URL)


def read_gold_table(table_name: str) -> pd.DataFrame | None:
    """Try to read a Gold Iceberg table. Returns None if not available."""
    try:
        catalog = get_catalog()
        table = catalog.load_table(f"gold.{table_name}")
        df = table.scan().to_pandas()
        if df.empty:
            return None
        return df
    except Exception:
        return None


def read_gold_or_fallback(
    gold_table: str,
    pg_query: str,
    source_label: str = "",
) -> tuple[pd.DataFrame, str]:
    """
    Read from Gold Iceberg table. If unavailable, fall back to PostgreSQL.
    Returns (dataframe, source_used) where source_used is "iceberg" or "postgres".
    """
    df = read_gold_table(gold_table)
    if df is not None and not df.empty:
        return df, "iceberg"

    engine = get_pg_engine()
    from sqlalchemy import text
    with engine.connect() as conn:
        df = pd.read_sql(text(pg_query), conn)
    return df, "postgres"


def show_data_source_badge(source: str):
    """Display a small badge indicating where the data comes from."""
    if source == "iceberg":
        st.caption(":green[Data source: Gold Iceberg tables (Nessie/MinIO)]")
    else:
        st.caption(":orange[Data source: PostgreSQL (Gold layer not yet populated — run the Spark pipeline)]")
