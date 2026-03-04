"""Sales Overview: Revenue, AOV, Top Products."""

import pandas as pd
import plotly.express as px
import streamlit as st

from gold_reader import read_gold_or_fallback, show_data_source_badge

st.set_page_config(page_title="Sales Overview", page_icon="📈", layout="wide")
st.title("📈 Sales Overview")

# ── Fallback queries (same logic as Gold tables but from PostgreSQL) ──

PG_SALES = """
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
"""

PG_TOP_PRODUCTS = """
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
"""


@st.cache_data(ttl=300)
def load_sales_data():
    df, source = read_gold_or_fallback("fact_sales", PG_SALES)
    if source == "iceberg" and not df.empty:
        # Aggregate from Gold grain (product × day) to daily totals
        df = (
            df.groupby("sale_date")
            .agg(
                order_count=("order_count", "sum"),
                revenue=("revenue", "sum"),
                unique_buyers=("unique_buyers", "sum"),
                units_sold=("units_sold", "sum"),
            )
            .reset_index()
            .sort_values("sale_date")
        )
    return df, source


@st.cache_data(ttl=300)
def load_top_products():
    df, source = read_gold_or_fallback("fact_sales", PG_TOP_PRODUCTS)
    if source == "iceberg" and not df.empty:
        df = (
            df.groupby(["product_name", "department_id"])
            .agg(
                revenue=("revenue", "sum"),
                units_sold=("units_sold", "sum"),
                order_count=("order_count", "sum"),
            )
            .reset_index()
            .nlargest(20, "revenue")
        )
    return df, source


sales_df, sales_src = load_sales_data()
top_products, products_src = load_top_products()

if sales_df.empty:
    st.warning("No sales data available yet. Run the seed script and create some orders.")
    st.stop()

show_data_source_badge(sales_src)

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
