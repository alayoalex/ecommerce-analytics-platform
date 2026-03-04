"""Conversion Funnel: View → Cart → Purchase drop-off analysis."""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from gold_reader import read_gold_or_fallback, show_data_source_badge

st.set_page_config(page_title="Conversion Funnel", page_icon="🔄", layout="wide")
st.title("🔄 Conversion Funnel")

# ── Fallback queries ──

PG_FUNNEL = """
    SELECT
        event_type,
        COUNT(*) AS event_count,
        COUNT(DISTINCT user_id) AS unique_users,
        COUNT(DISTINCT session_id) AS unique_sessions
    FROM user_events
    WHERE event_type IN ('view', 'click', 'add_to_cart', 'purchase', 'search')
    GROUP BY event_type
"""

PG_DAILY_EVENTS = """
    SELECT
        DATE(created_at) AS event_date,
        event_type,
        COUNT(*) AS event_count
    FROM user_events
    GROUP BY DATE(created_at), event_type
    ORDER BY event_date
"""


@st.cache_data(ttl=300)
def load_funnel_data():
    df, source = read_gold_or_fallback("fact_user_behavior", PG_FUNNEL)
    if source == "iceberg" and not df.empty:
        # Gold grain is user × day with columns: views, clicks, add_to_carts, purchases, searches, sessions
        funnel = pd.DataFrame([
            {"event_type": "view", "unique_users": (df["views"] > 0).sum(), "event_count": df["views"].sum()},
            {"event_type": "click", "unique_users": (df["clicks"] > 0).sum(), "event_count": df["clicks"].sum()},
            {"event_type": "add_to_cart", "unique_users": (df["add_to_carts"] > 0).sum(), "event_count": df["add_to_carts"].sum()},
            {"event_type": "purchase", "unique_users": (df["purchases"] > 0).sum(), "event_count": df["purchases"].sum()},
            {"event_type": "search", "unique_users": (df["searches"] > 0).sum(), "event_count": df["searches"].sum()},
        ])
        funnel["unique_sessions"] = 0  # not available at this grain
        return funnel, source
    return df, source


@st.cache_data(ttl=300)
def load_daily_events():
    df, source = read_gold_or_fallback("fact_user_behavior", PG_DAILY_EVENTS)
    if source == "iceberg" and not df.empty:
        # Melt the wide Gold table into long format for the daily chart
        melted = df.melt(
            id_vars=["event_date"],
            value_vars=["views", "clicks", "add_to_carts", "purchases", "searches"],
            var_name="event_type",
            value_name="event_count",
        )
        melted = melted.groupby(["event_date", "event_type"])["event_count"].sum().reset_index()
        return melted, source
    return df, source


funnel_df, funnel_src = load_funnel_data()
daily_df, daily_src = load_daily_events()

if funnel_df.empty:
    st.warning("No event data yet. Use the frontend to generate clickstream events.")
    st.stop()

show_data_source_badge(funnel_src)

# Funnel chart
funnel_order = ["view", "click", "add_to_cart", "purchase"]
funnel_data = []
for stage in funnel_order:
    row = funnel_df[funnel_df["event_type"] == stage]
    if not row.empty:
        funnel_data.append({"stage": stage, "count": int(row.iloc[0]["unique_users"])})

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
