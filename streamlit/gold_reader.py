"""
Shared module to read Gold Iceberg tables with PyIceberg, locating them through Nessie.
Falls back to PostgreSQL if the Gold layer is not yet populated.

Why not PyIceberg's REST catalog: Spark writes the tables through Nessie's *native* catalog
(``http://nessie:19120/api/v1``). PyIceberg's REST client appends ``/v1/config`` to its URI, so
pointing it at that URL gives a 404; and Nessie's own Iceberg REST endpoint (``/iceberg``)
answers "No default-warehouse configured" until the server is given warehouse + S3 settings.
Instead we ask Nessie's v2 API for each table's current metadata file and open it directly.
"""

import logging
import os
from functools import lru_cache

import pandas as pd
import requests
import streamlit as st
from pyiceberg.table import StaticTable
from sqlalchemy import create_engine

logger = logging.getLogger("gold_reader")

NESSIE_URI = os.getenv("NESSIE_URI", "http://nessie:19120/api/v1")
# Same server, v2 API (e.g. http://nessie:19120/api/v1 -> http://nessie:19120/api/v2)
NESSIE_API_V2 = os.getenv("NESSIE_API_V2", NESSIE_URI.rsplit("/api/", 1)[0] + "/api/v2")
NESSIE_REF = os.getenv("NESSIE_REF", "main")
S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://minio:9000")
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID", "minioadmin")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "minioadmin")
POSTGRES_URL = os.getenv("POSTGRES_URL", "postgresql://ecommerce:ecommerce@postgres:5433/ecommerce")

S3_PROPERTIES = {
    "s3.endpoint": S3_ENDPOINT,
    "s3.access-key-id": AWS_ACCESS_KEY_ID,
    "s3.secret-access-key": AWS_SECRET_ACCESS_KEY,
    "s3.region": "us-east-1",
    "s3.path-style-access": "true",
}


def get_metadata_location(table_name: str) -> str:
    """Current metadata file of ``gold.<table_name>`` on the Nessie reference."""
    resp = requests.get(
        f"{NESSIE_API_V2}/trees/{NESSIE_REF}/contents/gold.{table_name}", timeout=10
    )
    resp.raise_for_status()
    return resp.json()["content"]["metadataLocation"]


def load_gold_table(table_name: str) -> StaticTable:
    # Not cached on purpose: each Spark run creates a new metadata file, and the
    # dashboards' st.cache_data (ttl) already limits how often this runs.
    return StaticTable.from_metadata(get_metadata_location(table_name), properties=S3_PROPERTIES)


@lru_cache(maxsize=1)
def get_pg_engine():
    return create_engine(POSTGRES_URL)


def read_gold_table(table_name: str) -> pd.DataFrame | None:
    """Try to read a Gold Iceberg table. Returns None if not available."""
    try:
        df = load_gold_table(table_name).scan().to_pandas()
        if df.empty:
            logger.warning("Gold table %s is empty; using PostgreSQL fallback", table_name)
            return None
        return df
    except Exception:
        # Log why, otherwise a broken connection looks the same as "Gold not populated yet".
        logger.exception("Could not read Gold table %s; using PostgreSQL fallback", table_name)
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
