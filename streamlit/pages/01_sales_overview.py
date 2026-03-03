"""Sales Overview: Revenue, AOV, Top Products."""

import os

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy import create_engine, text

st.set_page_config(page_title="Sales Overview", page_icon="📈", layout="wide")
st.title("📈 Sales Overview")

POSTGRES_URL = os.getenv("POSTGRES_URL", "postgresql://ecommerce:ecommerce@localhost:5432/ecommerce")
engine = create_engine(POSTGRES_URL)


@st.cache_data(ttl=300)
def load_sales_data():
    """Load sales metrics from PostgreSQL (fallback when Gold layer isn't populated yet)."""
    query = text("""
        SELECT
            DATE(o.created_at) AS sale_date,
            COUNT(DISTINCT o.order_id) AS order_count,
            SUM(oi.unit_price * oi.quantity) AS revenue,
            COUNT(DISTINCT o.user_id) AS unique_buyers,
            SUM(oi.quantity) AS units_sold
        FROM orders o
        JOIN order_items oi ON o.order_id = oi.order_id
        GROUP BY DATE(o.created_at)
        ORDER BY sale_date
    """)
    with engine.connect() as conn:
        return pd.read_sql(query, conn)


@st.cache_data(ttl=300)
def load_top_products():
    query = text("""
        SELECT
            p.product_name,
            p.department_id,
            SUM(oi.unit_price * oi.quantity) AS revenue,
            SUM(oi.quantity) AS units_sold,
            COUNT(DISTINCT oi.order_id) AS order_count
        FROM order_items oi
        JOIN products p ON oi.product_id = p.product_id
        GROUP BY p.product_name, p.department_id
        ORDER BY revenue DESC
        LIMIT 20
    """)
    with engine.connect() as conn:
        return pd.read_sql(query, conn)


# Load data
sales_df = load_sales_data()
top_products = load_top_products()

if sales_df.empty:
    st.warning("No sales data available yet. Run the seed script and create some orders.")
    st.stop()

# KPI cards
total_revenue = sales_df["revenue"].sum()
total_orders = sales_df["order_count"].sum()
aov = total_revenue / total_orders if total_orders > 0 else 0
total_buyers = sales_df["unique_buyers"].sum()

col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Revenue", f"${total_revenue:,.2f}")
col2.metric("Total Orders", f"{total_orders:,}")
col3.metric("Avg Order Value", f"${aov:,.2f}")
col4.metric("Unique Buyers", f"{total_buyers:,}")

st.markdown("---")

# Revenue over time
col_left, col_right = st.columns(2)

with col_left:
    st.subheader("Revenue Trend")
    fig = px.line(sales_df, x="sale_date", y="revenue", labels={"revenue": "Revenue ($)", "sale_date": "Date"})
    fig.update_layout(height=350)
    st.plotly_chart(fig, use_container_width=True)

with col_right:
    st.subheader("Orders per Day")
    fig = px.bar(sales_df, x="sale_date", y="order_count", labels={"order_count": "Orders", "sale_date": "Date"})
    fig.update_layout(height=350)
    st.plotly_chart(fig, use_container_width=True)

# Top products
st.subheader("Top 20 Products by Revenue")
fig = px.bar(
    top_products,
    x="revenue",
    y="product_name",
    orientation="h",
    labels={"revenue": "Revenue ($)", "product_name": "Product"},
)
fig.update_layout(height=600, yaxis={"categoryorder": "total ascending"})
st.plotly_chart(fig, use_container_width=True)
