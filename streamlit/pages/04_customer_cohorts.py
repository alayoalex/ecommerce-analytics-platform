"""Customer Cohorts: Retention curves and lifetime value analysis."""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from gold_reader import read_gold_or_fallback, show_data_source_badge

st.set_page_config(page_title="Customer Cohorts", page_icon="👥", layout="wide")
st.title("👥 Customer Cohorts")

# ── Fallback queries ──

PG_USER_STATS = """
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
"""

PG_ORDER_FREQ = """
    SELECT
        user_id,
        order_dow,
        order_hour,
        COUNT(*) AS order_count
    FROM orders
    GROUP BY user_id, order_dow, order_hour
"""


@st.cache_data(ttl=300)
def load_user_stats():
    df, source = read_gold_or_fallback("agg_cohort_retention", PG_USER_STATS)
    if source == "iceberg" and not df.empty:
        # Gold grain: cohort_month × months_since_first with active_users, cohort_revenue, avg_order_value
        # We derive user-level-like stats from the cohort aggregation
        cohort_summary = (
            df.groupby("cohort_month")
            .agg(
                total_users=("active_users", "max"),  # month 0 = full cohort size
                lifetime_value=("cohort_revenue", "sum"),
            )
            .reset_index()
        )
        cohort_summary["avg_ltv"] = cohort_summary["lifetime_value"] / cohort_summary["total_users"]
        return cohort_summary, source
    return df, source


@st.cache_data(ttl=300)
def load_order_frequency():
    """Order frequency only available from PostgreSQL (no Gold equivalent)."""
    from gold_reader import get_pg_engine
    from sqlalchemy import text
    engine = get_pg_engine()
    with engine.connect() as conn:
        return pd.read_sql(text(PG_ORDER_FREQ), conn)


@st.cache_data(ttl=300)
def load_cohort_retention():
    """Load the full cohort retention matrix from Gold."""
    df, source = read_gold_or_fallback("agg_cohort_retention", "SELECT 1 WHERE FALSE")
    if source == "iceberg" and not df.empty:
        return df, source
    return pd.DataFrame(), source


user_stats, stats_src = load_user_stats()
order_freq = load_order_frequency()

if user_stats.empty:
    st.warning("No customer data available yet.")
    st.stop()

show_data_source_badge(stats_src)

if stats_src == "iceberg":
    # ── Iceberg-based cohort view ──
    total_customers = int(user_stats["total_users"].sum())
    avg_ltv = user_stats["avg_ltv"].mean()

    col1, col2 = st.columns(2)
    col1.metric("Total Customers (across cohorts)", f"{total_customers:,}")
    col2.metric("Avg Cohort LTV", f"${avg_ltv:,.2f}")

    st.markdown("---")

    # Cohort retention heatmap
    cohort_df, _ = load_cohort_retention()
    if not cohort_df.empty:
        st.subheader("Cohort Retention Heatmap")
        cohort_df["cohort_month"] = pd.to_datetime(cohort_df["cohort_month"]).dt.strftime("%Y-%m")
        pivot = cohort_df.pivot(index="cohort_month", columns="months_since_first", values="active_users").fillna(0)
        fig = go.Figure(
            data=go.Heatmap(
                z=pivot.values,
                x=[f"M+{c}" for c in pivot.columns],
                y=pivot.index,
                colorscale="Blues",
            )
        )
        fig.update_layout(height=400, xaxis_title="Months Since First Order", yaxis_title="Cohort")
        st.plotly_chart(fig, use_container_width=True)

    # Revenue by cohort
    st.subheader("Revenue by Cohort")
    fig = px.bar(user_stats, x="cohort_month", y="lifetime_value", labels={"lifetime_value": "Revenue ($)", "cohort_month": "Cohort"})
    fig.update_layout(height=350)
    st.plotly_chart(fig, use_container_width=True)

else:
    # ── PostgreSQL fallback (original logic) ──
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
        fig = px.histogram(user_stats, x="lifetime_value", nbins=50, labels={"lifetime_value": "Lifetime Value ($)"})
        fig.update_layout(height=350)
        st.plotly_chart(fig, use_container_width=True)

    with col_right:
        st.subheader("Order Frequency Distribution")
        fig = px.histogram(user_stats, x="total_orders", nbins=30, labels={"total_orders": "Number of Orders"})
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
