"""Inventory Health: Stock levels, turnover rates, restock alerts."""

import pandas as pd
import plotly.express as px
import streamlit as st

from gold_reader import read_gold_or_fallback, show_data_source_badge

st.set_page_config(page_title="Inventory Health", page_icon="📦", layout="wide")
st.title("📦 Inventory Health")

# ── Fallback queries ──

PG_STOCK_LEVELS = """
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
"""

PG_DEPT_INVENTORY = """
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
"""


@st.cache_data(ttl=300)
def load_stock_levels():
    df, source = read_gold_or_fallback("dim_products", PG_STOCK_LEVELS)
    if source == "iceberg" and not df.empty:
        # Gold dim_products has: product_id, product_name, aisle_id, department_id,
        # price, stock_quantity, is_active, lifetime_units_sold, lifetime_revenue, unique_buyers, total_orders
        df = df[df["is_active"] == True].copy()
        df["units_sold"] = df["lifetime_units_sold"]
        df["stock_status"] = pd.cut(
            df["stock_quantity"],
            bins=[-1, 10, 50, 200, float("inf")],
            labels=["Critical", "Low", "Normal", "Overstocked"],
        )
        # Gold doesn't have department/aisle names — leave as IDs
        if "department" not in df.columns:
            df["department"] = df["department_id"].astype(str)
        if "aisle" not in df.columns:
            df["aisle"] = df["aisle_id"].astype(str)
        df = df.sort_values("stock_quantity").head(500)
    return df, source


@st.cache_data(ttl=300)
def load_department_inventory():
    df, source = read_gold_or_fallback("dim_products", PG_DEPT_INVENTORY)
    if source == "iceberg" and not df.empty:
        active = df[df["is_active"] == True].copy()
        dept_col = "department" if "department" in active.columns else "department_id"
        dept_df = (
            active.groupby(dept_col)
            .agg(
                product_count=("product_id", "count"),
                avg_stock=("stock_quantity", "mean"),
                total_stock=("stock_quantity", "sum"),
                critical_count=("stock_quantity", lambda x: (x <= 10).sum()),
            )
            .reset_index()
            .rename(columns={dept_col: "department"})
            .sort_values("critical_count", ascending=False)
        )
        return dept_df, source
    return df, source


stock_df, stock_src = load_stock_levels()
dept_df, dept_src = load_department_inventory()

if stock_df.empty:
    st.warning("No inventory data available.")
    st.stop()

show_data_source_badge(stock_src)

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
