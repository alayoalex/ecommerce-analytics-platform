"""
Bronze → Silver: Join tables into star schema, apply SCD Type 2 for products, cleanse data.

Run: spark-submit --master spark://spark-master:7077 /opt/spark-jobs/bronze_to_silver.py
"""

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.window import Window
from pyspark.sql.types import StructType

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


def normalize_debezium_envelope(df, table_name):
    """Flatten Debezium payload variants: payload.after.* or payload.*."""
    if df is None:
        return None

    if "payload" not in df.columns:
        return df

    payload_field = next((field for field in df.schema.fields if field.name == "payload"), None)
    if payload_field is None or not isinstance(payload_field.dataType, StructType):
        return df

    payload_struct = payload_field.dataType
    after_field = next((field for field in payload_struct.fields if field.name == "after"), None)
    if after_field is not None and isinstance(after_field.dataType, StructType):
        payload_columns = [field.name for field in after_field.dataType.fields]
        payload_projection = "payload.after"
    else:
        payload_columns = [field.name for field in payload_struct.fields]
        payload_projection = "payload"

    if not payload_columns:
        return df

    metadata_columns = [
        (
            F.col("_cdc_timestamp")
            if "_cdc_timestamp" in df.columns
            else (F.col("payload.ts_ms").alias("_cdc_timestamp") if "ts_ms" in payload_columns else F.lit(None).cast("long").alias("_cdc_timestamp"))
        ),
        F.col("_ingested_at") if "_ingested_at" in df.columns else F.current_timestamp().alias("_ingested_at"),
        F.col("_partition_date") if "_partition_date" in df.columns else F.current_date().alias("_partition_date"),
    ]

    normalized = df.select(
        *[F.col(f"{payload_projection}.{column}").alias(column) for column in payload_columns],
        *metadata_columns,
    )
    non_empty_after = None
    for column in payload_columns:
        condition = F.col(column).isNotNull()
        non_empty_after = condition if non_empty_after is None else (non_empty_after | condition)

    if non_empty_after is not None:
        normalized = normalized.filter(non_empty_after)

    print(f"Normalized Debezium envelope for {table_name}")
    return normalized


# ── Read Bronze Tables (core — required) ──
users = spark.read.format("iceberg").load("nessie.bronze.users")
products = spark.read.format("iceberg").load("nessie.bronze.products")
orders = spark.read.format("iceberg").load("nessie.bronze.orders")
order_items = spark.read.format("iceberg").load("nessie.bronze.order_items")

# ── Read Bronze Tables (optional — may not have data yet) ──
user_events = try_load("nessie.bronze.user_events")
inventory = try_load("nessie.bronze.inventory_movements")

users = normalize_debezium_envelope(users, "users")
products = normalize_debezium_envelope(products, "products")
orders = normalize_debezium_envelope(orders, "orders")
order_items = normalize_debezium_envelope(order_items, "order_items")

user_events = normalize_debezium_envelope(user_events, "user_events")
inventory = normalize_debezium_envelope(inventory, "inventory_movements")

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
# Bronze keeps every CDC version of a row (orders: pending + completed; products: one per stock
# change). Joining against all versions multiplies each order item by (#order versions x
# #product versions), so join against the latest version only.
def latest_version(df, key, *order_by):
    w = Window.partitionBy(key).orderBy(*order_by)
    return df.withColumn("_rn", F.row_number().over(w)).filter(F.col("_rn") == 1).drop("_rn")


orders_latest = latest_version(
    orders, "order_id",
    F.col("updated_at").desc_nulls_last(),
    F.when(F.col("status") == "completed", 1).otherwise(0).desc(),  # tie-break: completed wins
)
products_latest = latest_version(products, "product_id", F.col("updated_at").desc_nulls_last())

fact_order_items = (
    order_items
    .join(
        orders_latest.select("order_id", "user_id", "order_dow", "order_hour", F.col("created_at").alias("order_date")),
        "order_id",
        "left"
    )
    .join(
        products_latest.select("product_id", "product_name", "aisle_id", "department_id", "price"),
        "product_id",
        "left",
    )
    .withColumn("line_total", F.col("unit_price") * F.col("quantity"))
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
