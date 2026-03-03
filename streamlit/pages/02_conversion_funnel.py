"""Conversion Funnel: View → Cart → Purchase drop-off analysis."""

import os

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy import create_engine, text

st.set_page_config(page_title="Conversion Funnel", page_icon="🔄", layout="wide")
st.title("🔄 Conversion Funnel")

POSTGRES_URL = os.getenv("POSTGRES_URL", "postgresql://ecommerce:ecommerce@localhost:5432/ecommerce")
engine = create_engine(POSTGRES_URL)


@st.cache_data(ttl=300)
def load_funnel_data():
    """Load event counts by type for funnel visualization."""
    query = text("""
        SELECT
            event_type,
            COUNT(*) AS event_count,
            COUNT(DISTINCT user_id) AS unique_users,
            COUNT(DISTINCT session_id) AS unique_sessions
        FROM user_events
        WHERE event_type IN ('view', 'click', 'add_to_cart', 'purchase', 'search')
        GROUP BY event_type
    """)
    with engine.connect() as conn:
        return pd.read_sql(query, conn)


@st.cache_data(ttl=300)
def load_daily_events():
    query = text("""
        SELECT
            DATE(created_at) AS event_date,
            event_type,
            COUNT(*) AS event_count
        FROM user_events
        GROUP BY DATE(created_at), event_type
        ORDER BY event_date
    """)
    with engine.connect() as conn:
        return pd.read_sql(query, conn)


funnel_df = load_funnel_data()
daily_df = load_daily_events()

if funnel_df.empty:
    st.warning("No event data yet. Use the frontend to generate clickstream events.")
    st.stop()

# Funnel chart
funnel_order = ["view", "click", "add_to_cart", "purchase"]
funnel_data = []
for stage in funnel_order:
    row = funnel_df[funnel_df["event_type"] == stage]
    if not row.empty:
        funnel_data.append({"stage": stage, "count": row.iloc[0]["unique_users"]})

if funnel_data:
    st.subheader("User Conversion Funnel")
    fig = go.Figure(
        go.Funnel(
            y=[d["stage"].replace("_", " ").title() for d in funnel_data],
            x=[d["count"] for d in funnel_data],
            textinfo="value+percent previous",
        )
    )
    fig.update_layout(height=400)
    st.plotly_chart(fig, use_container_width=True)

    # Drop-off metrics
    st.subheader("Stage Drop-off Rates")
    cols = st.columns(len(funnel_data) - 1)
    for i, col in enumerate(cols):
        current = funnel_data[i]["count"]
        next_val = funnel_data[i + 1]["count"]
        drop_rate = ((current - next_val) / current * 100) if current > 0 else 0
        col.metric(
            f"{funnel_data[i]['stage']} → {funnel_data[i+1]['stage']}",
            f"{drop_rate:.1f}% drop",
        )

# Event volume over time
if not daily_df.empty:
    st.subheader("Daily Event Volume")
    import plotly.express as px

    fig = px.line(
        daily_df,
        x="event_date",
        y="event_count",
        color="event_type",
        labels={"event_count": "Events", "event_date": "Date"},
    )
    fig.update_layout(height=350)
    st.plotly_chart(fig, use_container_width=True)

# Summary table
st.subheader("Event Summary")
st.dataframe(funnel_df, use_container_width=True)
