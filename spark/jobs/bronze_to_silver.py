"""
Bronze → Silver: Join tables into star schema, apply SCD Type 2 for products, cleanse data.

Run: spark-submit --master spark://spark-master:7077 /opt/spark-jobs/bronze_to_silver.py
"""

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.window import Window

spark = (
    SparkSession.builder
    .appName("BronzeToSilver")
    .getOrCreate()
)

# Ensure Silver namespace exists in Nessie catalog
spark.sql("CREATE NAMESPACE IF NOT EXISTS nessie.silver")


def try_load(table_path):
    """Try to load an Iceberg table, return None if it doesn't exist."""
    try:
        return spark.read.format("iceberg").load(table_path)
    except Exception as e:
        print(f"Skipping {table_path}: {e}")
        return None


# ── Read Bronze Tables (core — required) ──
users = spark.read.format("iceberg").load("nessie.bronze.users")
products = spark.read.format("iceberg").load("nessie.bronze.products")
orders = spark.read.format("iceberg").load("nessie.bronze.orders")
order_items = spark.read.format("iceberg").load("nessie.bronze.order_items")

# ── Read Bronze Tables (optional — may not have data yet) ──
user_events = try_load("nessie.bronze.user_events")
inventory = try_load("nessie.bronze.inventory_movements")

# ── SCD Type 2 for Products ──
# Track changes over time: valid_from / valid_to windows
product_window = Window.partitionBy("product_id").orderBy("_ingested_at")

products_scd2 = (
    products
    .withColumn("valid_from", F.col("_ingested_at"))
    .withColumn(
        "valid_to",
        F.coalesce(
            F.lead("_ingested_at").over(product_window),
            F.lit("9999-12-31").cast("timestamp"),
        ),
    )
    .withColumn("is_current", F.when(F.col("valid_to") == "9999-12-31", True).otherwise(False))
    .drop("_cdc_timestamp", "_row_num", "_partition_date")
)

products_scd2.writeTo("nessie.silver.dim_products_history").using("iceberg").createOrReplace()
print(f"Silver: dim_products_history — {products_scd2.count()} rows")

# ── Silver Fact: Order Items enriched ──
fact_order_items = (
    order_items
    .join(orders.select("order_id", "user_id", "order_dow", "order_hour", "created_at"), "order_id", "left")
    .join(
        products.select("product_id", "product_name", "aisle_id", "department_id", "price"),
        "product_id",
        "left",
    )
    .withColumn("line_total", F.col("unit_price") * F.col("quantity"))
    .withColumnRenamed("created_at", "order_date")
    .drop("_cdc_timestamp", "_ingested_at", "_partition_date")
)

fact_order_items.writeTo("nessie.silver.fact_order_items").using("iceberg").createOrReplace()
print(f"Silver: fact_order_items — {fact_order_items.count()} rows")

# ── Silver: Users cleansed ──
users_clean = (
    users
    .select("id", "email", "full_name", "is_active", "created_at")
    .withColumnRenamed("id", "user_id")
    .dropDuplicates(["user_id"])
    .withColumn("email_domain", F.split(F.col("email"), "@").getItem(1))
)

users_clean.writeTo("nessie.silver.dim_users").using("iceberg").createOrReplace()
print(f"Silver: dim_users — {users_clean.count()} rows")

# ── Silver: User Events cleansed (optional) ──
if user_events is not None:
    events_clean = (
        user_events
        .filter(F.col("event_type").isNotNull())
        .withColumn("event_date", F.to_date("created_at"))
        .withColumn("event_hour", F.hour("created_at"))
        .drop("_cdc_timestamp", "_ingested_at", "_partition_date")
    )

    events_clean.writeTo("nessie.silver.fact_user_events").using("iceberg").partitionedBy(F.days("event_date")).createOrReplace()
    print(f"Silver: fact_user_events — {events_clean.count()} rows")
else:
    print("Silver: fact_user_events — SKIPPED (no bronze data)")

# ── Silver: Inventory cleansed (optional) ──
if inventory is not None:
    inventory_clean = (
        inventory
        .withColumn("movement_date", F.to_date("created_at"))
        .drop("_cdc_timestamp", "_ingested_at", "_partition_date")
    )

    inventory_clean.writeTo("nessie.silver.fact_inventory").using("iceberg").createOrReplace()
    print(f"Silver: fact_inventory — {inventory_clean.count()} rows")
else:
    print("Silver: fact_inventory — SKIPPED (no bronze data)")

print("Bronze → Silver complete.")
spark.stop()
