"""
Silver → Gold: Aggregate KPI tables for dashboard consumption.

Gold tables:
  - fact_sales: revenue per product per day
  - fact_user_behavior: conversion funnel (view → cart → purchase)
  - dim_products: enriched current product dimension
  - agg_inventory_daily: stock levels and turnover
  - agg_cohort_retention: user cohort retention and LTV

Run: spark-submit --master spark://spark-master:7077 /opt/spark-jobs/silver_to_gold.py
"""

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

spark = (
    SparkSession.builder
    .appName("SilverToGold")
    .getOrCreate()
)

# Ensure Gold namespace exists in Nessie catalog
spark.sql("CREATE NAMESPACE IF NOT EXISTS nessie.gold")


def try_load(table_path):
    """Try to load an Iceberg table, return None if it doesn't exist."""
    try:
        return spark.read.format("iceberg").load(table_path)
    except Exception as e:
        print(f"Skipping {table_path}: {e}")
        return None


# ── Read Silver Tables (core — required) ──
fact_orders = spark.read.format("iceberg").load("nessie.silver.fact_order_items")
dim_users = spark.read.format("iceberg").load("nessie.silver.dim_users")
dim_products = spark.read.format("iceberg").load("nessie.silver.dim_products_history")

# ── Read Silver Tables (optional — may not have data yet) ──
fact_events = try_load("nessie.silver.fact_user_events")
fact_inventory = try_load("nessie.silver.fact_inventory")

# ══════════════════════════════════════════════════════════
# GOLD 1: fact_sales — Revenue aggregated by product × day
# ══════════════════════════════════════════════════════════
fact_sales = (
    fact_orders
    .withColumn("sale_date", F.to_date("order_date"))
    .groupBy("sale_date", "product_id", "department_id", "aisle_id")
    .agg(
        F.first("product_name", ignorenulls=True).alias("product_name"),
        F.sum("line_total").alias("revenue"),
        F.sum("quantity").alias("units_sold"),
        F.approx_count_distinct("order_id", rsd=0.02).alias("order_count"),
        F.approx_count_distinct("user_id", rsd=0.02).alias("unique_buyers"),
        F.avg("unit_price").alias("avg_price"),
    )
)

fact_sales.writeTo("nessie.gold.fact_sales").using("iceberg").partitionedBy(F.months("sale_date")).createOrReplace()
print("Gold: fact_sales — write complete")

# ══════════════════════════════════════════════════════════
# GOLD 2: fact_user_behavior — Conversion funnel (optional)
# ══════════════════════════════════════════════════════════
if fact_events is not None:
    fact_user_behavior = (
        fact_events
        .groupBy("user_id", "event_date")
        .agg(
            F.sum(F.when(F.col("event_type") == "view", 1).otherwise(0)).alias("views"),
            F.sum(F.when(F.col("event_type") == "click", 1).otherwise(0)).alias("clicks"),
            F.sum(F.when(F.col("event_type") == "add_to_cart", 1).otherwise(0)).alias("add_to_carts"),
            F.sum(F.when(F.col("event_type") == "purchase", 1).otherwise(0)).alias("purchases"),
            F.sum(F.when(F.col("event_type") == "search", 1).otherwise(0)).alias("searches"),
            F.countDistinct("session_id").alias("sessions"),
        )
    )

    fact_user_behavior.writeTo("nessie.gold.fact_user_behavior").using("iceberg").createOrReplace()
    print("Gold: fact_user_behavior — write complete")
else:
    print("Gold: fact_user_behavior — SKIPPED (no silver data)")

# ══════════════════════════════════════════════════════════
# GOLD 3: dim_products — Enriched current product dimension
# ══════════════════════════════════════════════════════════
current_products = dim_products.filter(F.col("is_current") == True)

product_stats = (
    fact_orders
    .groupBy("product_id")
    .agg(
        F.sum("quantity").alias("lifetime_units_sold"),
        F.sum("line_total").alias("lifetime_revenue"),
        F.countDistinct("user_id").alias("unique_buyers"),
        F.countDistinct("order_id").alias("total_orders"),
    )
)

gold_products = (
    current_products
    .join(product_stats, "product_id", "left")
    .select(
        "product_id", "product_name", "aisle_id", "department_id", "price",
        "stock_quantity", "is_active",
        F.coalesce("lifetime_units_sold", F.lit(0)).alias("lifetime_units_sold"),
        F.coalesce("lifetime_revenue", F.lit(0.0)).alias("lifetime_revenue"),
        F.coalesce("unique_buyers", F.lit(0)).alias("unique_buyers"),
        F.coalesce("total_orders", F.lit(0)).alias("total_orders"),
    )
)

gold_products.writeTo("nessie.gold.dim_products").using("iceberg").createOrReplace()
print("Gold: dim_products — write complete")

# ══════════════════════════════════════════════════════════
# GOLD 4: agg_inventory_daily — Stock levels & turnover (optional)
# ══════════════════════════════════════════════════════════
if fact_inventory is not None:
    agg_inventory = (
        fact_inventory
        .groupBy("product_id", "movement_date")
        .agg(
            F.sum(F.when(F.col("movement_type") == "restock", F.col("quantity")).otherwise(0)).alias("restocked"),
            F.sum(F.when(F.col("movement_type") == "sale", F.abs(F.col("quantity"))).otherwise(0)).alias("sold"),
            F.sum(F.when(F.col("movement_type") == "return", F.col("quantity")).otherwise(0)).alias("returned"),
            F.sum("quantity").alias("net_movement"),
        )
    )

    agg_inventory.writeTo("nessie.gold.agg_inventory_daily").using("iceberg").createOrReplace()
    print("Gold: agg_inventory_daily — write complete")
else:
    print("Gold: agg_inventory_daily — SKIPPED (no silver data)")

# ══════════════════════════════════════════════════════════
# GOLD 5: agg_cohort_retention — User cohorts & LTV
# ══════════════════════════════════════════════════════════
# Cohort = month of first order
user_first_order = (
    fact_orders
    .groupBy("user_id")
    .agg(F.min(F.to_date("order_date")).alias("first_order_date"))
    .withColumn("cohort_month", F.date_trunc("month", "first_order_date"))
)

user_order_months = (
    fact_orders
    .withColumn("order_month", F.date_trunc("month", F.to_date("order_date")))
    .select("user_id", "order_month", "line_total")
    .join(user_first_order.select("user_id", "cohort_month"), "user_id")
    .withColumn(
        "months_since_first",
        F.months_between("order_month", "cohort_month").cast("int"),
    )
)

agg_cohort = (
    user_order_months
    .groupBy("cohort_month", "months_since_first")
    .agg(
        F.countDistinct("user_id").alias("active_users"),
        F.sum("line_total").alias("cohort_revenue"),
        F.avg("line_total").alias("avg_order_value"),
    )
)

agg_cohort.writeTo("nessie.gold.agg_cohort_retention").using("iceberg").createOrReplace()
print("Gold: agg_cohort_retention — write complete")

print("Silver → Gold complete.")
spark.stop()
