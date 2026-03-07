"""
Raw → Bronze: Read CDC JSON from s3://raw, deduplicate, enforce schema, write Iceberg to s3://bronze.

Run: spark-submit --master spark://spark-master:7077 /opt/spark-jobs/raw_to_bronze.py
"""

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.window import Window

spark = (
    SparkSession.builder
    .appName("RawToBronze")
    .getOrCreate()
)

# Ensure Bronze namespace exists in Nessie catalog
spark.sql("CREATE NAMESPACE IF NOT EXISTS nessie.bronze")

# Tables to process from CDC
CDC_TABLES = ["users", "products", "orders", "order_items", "user_events", "inventory_movements"]

for table_name in CDC_TABLES:
    raw_path = f"s3a://raw/topics/ecommerce.public.{table_name}/"

    try:
        raw_df = spark.read.json(raw_path)
    except Exception as e:
        print(f"Skipping {table_name}: {e}")
        continue

    if raw_df.rdd.isEmpty():
        print(f"Skipping {table_name}: no data")
        continue

    # Flatten Debezium envelope — extract 'after' payload
    if "after" in raw_df.columns:
        raw_df = raw_df.select("after.*", F.col("ts_ms").alias("_cdc_timestamp"))
    else:
        raw_df = raw_df.withColumn("_cdc_timestamp", F.current_timestamp().cast("long") * 1000)

    # Add ingestion metadata
    raw_df = raw_df.withColumn("_ingested_at", F.current_timestamp())

    # Deduplicate by primary key + CDC timestamp (keep latest version)
    pk_col = "id" if "id" in raw_df.columns else raw_df.columns[0]
    window = Window.partitionBy(pk_col).orderBy(F.col("_cdc_timestamp").desc())
    deduped_df = (
        raw_df
        .withColumn("_row_num", F.row_number().over(window))
        .filter(F.col("_row_num") == 1)
        .drop("_row_num")
    )

    # Add partition column
    deduped_df = deduped_df.withColumn("_partition_date", F.current_date())

    # Write to Iceberg (Bronze layer)
    iceberg_table = f"nessie.bronze.{table_name}"
    (
        deduped_df
        .writeTo(iceberg_table)
        .using("iceberg")
        .partitionedBy(F.days("_partition_date"))
        .createOrReplace()
    )

    row_count = deduped_df.count()
    print(f"Bronze: {table_name} — {row_count} rows written")

print("Raw → Bronze complete.")
spark.stop()
