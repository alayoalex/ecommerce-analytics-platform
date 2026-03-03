"""Inventory Health: Stock levels, turnover rates, restock alerts."""

import os

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import create_engine, text

st.set_page_config(page_title="Inventory Health", page_icon="📦", layout="wide")
st.title("📦 Inventory Health")

POSTGRES_URL = os.getenv("POSTGRES_URL", "postgresql://ecommerce:ecommerce@localhost:5432/ecommerce")
engine = create_engine(POSTGRES_URL)


@st.cache_data(ttl=300)
def load_stock_levels():
    query = text("""
        SELECT
            p.product_id,
            p.product_name,
            d.department,
            a.aisle,
            p.stock_quantity,
            p.price,
            COALESCE(sales.units_sold, 0) AS units_sold,
            CASE
                WHEN p.stock_quantity <= 10 THEN 'Critical'
                WHEN p.stock_quantity <= 50 THEN 'Low'
                WHEN p.stock_quantity <= 200 THEN 'Normal'
                ELSE 'Overstocked'
            END AS stock_status
        FROM products p
        LEFT JOIN departments d ON p.department_id = d.department_id
        LEFT JOIN aisles a ON p.aisle_id = a.aisle_id
        LEFT JOIN (
            SELECT product_id, SUM(quantity) AS units_sold
            FROM order_items
            GROUP BY product_id
        ) sales ON p.product_id = sales.product_id
        WHERE p.is_active = TRUE
        ORDER BY p.stock_quantity ASC
        LIMIT 500
    """)
    with engine.connect() as conn:
        return pd.read_sql(query, conn)


@st.cache_data(ttl=300)
def load_department_inventory():
    query = text("""
        SELECT
            d.department,
            COUNT(*) AS product_count,
            AVG(p.stock_quantity) AS avg_stock,
            SUM(p.stock_quantity) AS total_stock,
            SUM(CASE WHEN p.stock_quantity <= 10 THEN 1 ELSE 0 END) AS critical_count
        FROM products p
        JOIN departments d ON p.department_id = d.department_id
        WHERE p.is_active = TRUE
        GROUP BY d.department
        ORDER BY critical_count DESC
    """)
    with engine.connect() as conn:
        return pd.read_sql(query, conn)


stock_df = load_stock_levels()
dept_df = load_department_inventory()

if stock_df.empty:
    st.warning("No inventory data available.")
    st.stop()

# KPI cards
total_products = len(stock_df)
critical = len(stock_df[stock_df["stock_status"] == "Critical"])
low = len(stock_df[stock_df["stock_status"] == "Low"])
avg_stock = stock_df["stock_quantity"].mean()

col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Products", f"{total_products:,}")
col2.metric("Critical Stock", f"{critical}", delta=f"-{critical}" if critical > 0 else None, delta_color="inverse")
col3.metric("Low Stock", f"{low}")
col4.metric("Avg Stock Level", f"{avg_stock:.0f}")

st.markdown("---")

# Stock status distribution
col_left, col_right = st.columns(2)

with col_left:
    st.subheader("Stock Status Distribution")
    status_counts = stock_df["stock_status"].value_counts().reset_index()
    status_counts.columns = ["status", "count"]
    fig = px.pie(
        status_counts,
        values="count",
        names="status",
        color="status",
        color_discrete_map={
            "Critical": "#ef4444",
            "Low": "#f59e0b",
            "Normal": "#22c55e",
            "Overstocked": "#3b82f6",
        },
    )
    fig.update_layout(height=350)
    st.plotly_chart(fig, use_container_width=True)

with col_right:
    st.subheader("Department Inventory Summary")
    if not dept_df.empty:
        fig = px.bar(
            dept_df.head(15),
            x="department",
            y="critical_count",
            color="avg_stock",
            labels={"critical_count": "Critical Items", "department": "Department"},
        )
        fig.update_layout(height=350, xaxis_tickangle=-45)
        st.plotly_chart(fig, use_container_width=True)

# Critical items table
st.subheader("Critical Stock Items (<=10 units)")
critical_items = stock_df[stock_df["stock_status"] == "Critical"][
    ["product_name", "department", "aisle", "stock_quantity", "units_sold", "price"]
]
if not critical_items.empty:
    st.dataframe(critical_items, use_container_width=True)
else:
    st.success("No products at critical stock levels.")
