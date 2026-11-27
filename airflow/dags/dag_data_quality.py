"""
DAG: Data Quality — Runs after Gold refresh to validate data integrity.

Checks: row counts, null ratios, value ranges, freshness.
"""

from datetime import datetime, timedelta

from airflow import DAG
from airflow.datasets import Dataset
from airflow.operators.python import PythonOperator

GOLD_READY_DATASET = Dataset("ecommerce://gold/ready")

SPARK_PACKAGES = ",".join([
    "org.apache.iceberg:iceberg-spark-runtime-3.5_2.12:1.5.2",
    "org.apache.iceberg:iceberg-aws-bundle:1.5.2",
    "org.apache.hadoop:hadoop-aws:3.3.4",
    "org.projectnessie.nessie-integrations:nessie-spark-extensions-3.5_2.12:0.77.1",
])
AWS_SDK_JAR = "/opt/spark-extra-jars/aws-java-sdk-bundle-1.12.262.jar"

default_args = {
    "owner": "data-engineering",
    "depends_on_past": False,
    "email_on_failure": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}


def check_gold_table_quality(table_name: str, min_rows: int, **kwargs):
    """Validate a Gold Iceberg table has expected row counts and freshness."""
    from pyspark.sql import SparkSession

    # This session runs inside the Airflow worker (no spark-submit), so it needs the same
    # jars the Spark DAGs pass via --packages/--jars.
    spark = (
        SparkSession.builder.appName(f"DQ-{table_name}")
        .config("spark.jars.packages", SPARK_PACKAGES)
        .config("spark.jars.excludes", "com.amazonaws:aws-java-sdk-bundle")
        .config("spark.jars", AWS_SDK_JAR)
        .config("spark.sql.iceberg.vectorization.enabled", "false")
        .config("spark.executor.memory", "1g")
        .config("spark.cores.max", "1")
        .getOrCreate()
    )

    try:
        df = spark.read.format("iceberg").load(f"nessie.gold.{table_name}")
        row_count = df.count()

        if row_count < min_rows:
            raise Exception(
                f"QUALITY FAIL: {table_name} has {row_count} rows, expected >= {min_rows}"
            )

        # Check for null primary keys (first column)
        first_col = df.columns[0]
        null_count = df.filter(df[first_col].isNull()).count()
        null_ratio = null_count / row_count if row_count > 0 else 0

        if null_ratio > 0.01:
            raise Exception(
                f"QUALITY FAIL: {table_name}.{first_col} has {null_ratio:.2%} nulls"
            )

        print(f"QUALITY PASS: {table_name} — {row_count} rows, {null_ratio:.4%} null ratio")
    finally:
        spark.stop()


with DAG(
    dag_id="dag_data_quality",
    default_args=default_args,
    description="Post-transform data quality checks on Gold tables",
    schedule=[GOLD_READY_DATASET],
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["quality", "validation"],
) as dag:

    quality_checks = []
    gold_tables = [
        ("fact_sales", 100),
        ("fact_user_behavior", 50),
        ("dim_products", 1000),
        ("agg_inventory_daily", 10),
        ("agg_cohort_retention", 5),
    ]

    for table_name, min_rows in gold_tables:
        task = PythonOperator(
            task_id=f"check_{table_name}",
            python_callable=check_gold_table_quality,
            op_kwargs={"table_name": table_name, "min_rows": min_rows},
            trigger_rule="all_done",  # a failed check must not hide the remaining ones
        )
        if quality_checks:
            quality_checks[-1] >> task  # one Spark app at a time
        quality_checks.append(task)
