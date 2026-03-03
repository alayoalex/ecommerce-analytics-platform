"""Customer Cohorts: Retention curves and lifetime value analysis."""

import os

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy import create_engine, text

st.set_page_config(page_title="Customer Cohorts", page_icon="👥", layout="wide")
st.title("👥 Customer Cohorts")

POSTGRES_URL = os.getenv("POSTGRES_URL", "postgresql://ecommerce:ecommerce@localhost:5432/ecommerce")
engine = create_engine(POSTGRES_URL)


@st.cache_data(ttl=300)
def load_user_stats():
    """User-level aggregated stats."""
    query = text("""
        SELECT
            u.id AS user_id,
            u.created_at AS signup_date,
            COUNT(DISTINCT o.order_id) AS total_orders,
            COALESCE(SUM(oi.unit_price * oi.quantity), 0) AS lifetime_value,
            MIN(o.created_at) AS first_order,
            MAX(o.created_at) AS last_order
        FROM users u
        LEFT JOIN orders o ON u.id = o.user_id
        LEFT JOIN order_items oi ON o.order_id = oi.order_id
        GROUP BY u.id, u.created_at
        HAVING COUNT(DISTINCT o.order_id) > 0
        LIMIT 10000
    """)
    with engine.connect() as conn:
        return pd.read_sql(query, conn)


@st.cache_data(ttl=300)
def load_order_frequency():
    query = text("""
        SELECT
            user_id,
            order_dow,
            order_hour,
            COUNT(*) AS order_count
        FROM orders
        GROUP BY user_id, order_dow, order_hour
    """)
    with engine.connect() as conn:
        return pd.read_sql(query, conn)


user_stats = load_user_stats()
order_freq = load_order_frequency()

if user_stats.empty:
    st.warning("No customer data available yet.")
    st.stop()

# KPI cards
total_customers = len(user_stats)
avg_ltv = user_stats["lifetime_value"].mean()
avg_orders = user_stats["total_orders"].mean()
repeat_rate = len(user_stats[user_stats["total_orders"] > 1]) / total_customers * 100

col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Customers", f"{total_customers:,}")
col2.metric("Avg Lifetime Value", f"${avg_ltv:,.2f}")
col3.metric("Avg Orders/Customer", f"{avg_orders:.1f}")
col4.metric("Repeat Purchase Rate", f"{repeat_rate:.1f}%")

st.markdown("---")

# LTV Distribution
col_left, col_right = st.columns(2)

with col_left:
    st.subheader("Customer LTV Distribution")
    fig = px.histogram(
        user_stats,
        x="lifetime_value",
        nbins=50,
        labels={"lifetime_value": "Lifetime Value ($)"},
    )
    fig.update_layout(height=350)
    st.plotly_chart(fig, use_container_width=True)

with col_right:
    st.subheader("Order Frequency Distribution")
    fig = px.histogram(
        user_stats,
        x="total_orders",
        nbins=30,
        labels={"total_orders": "Number of Orders"},
    )
    fig.update_layout(height=350)
    st.plotly_chart(fig, use_container_width=True)

# Day-of-week × Hour heatmap
if not order_freq.empty:
    st.subheader("Order Heatmap: Day of Week x Hour")
    heatmap_data = (
        order_freq.groupby(["order_dow", "order_hour"])["order_count"]
        .sum()
        .reset_index()
    )
    pivot = heatmap_data.pivot(index="order_dow", columns="order_hour", values="order_count").fillna(0)

    days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    fig = go.Figure(
        data=go.Heatmap(
            z=pivot.values,
            x=[f"{h}:00" for h in pivot.columns],
            y=[days[int(d)] if int(d) < len(days) else str(d) for d in pivot.index],
            colorscale="Blues",
        )
    )
    fig.update_layout(height=300, xaxis_title="Hour of Day", yaxis_title="Day of Week")
    st.plotly_chart(fig, use_container_width=True)

# Top customers
st.subheader("Top 20 Customers by LTV")
top_customers = user_stats.nlargest(20, "lifetime_value")[
    ["user_id", "total_orders", "lifetime_value"]
].reset_index(drop=True)
top_customers["lifetime_value"] = top_customers["lifetime_value"].apply(lambda x: f"${x:,.2f}")
st.dataframe(top_customers, use_container_width=True)
