"""
DAG: Gold Refresh — Daily at 04:00 UTC (after Silver completes).

Aggregates Silver layer into Gold KPI tables for dashboard consumption.
"""

from datetime import datetime, timedelta

from airflow import DAG
from airflow.datasets import Dataset
from airflow.operators.bash import BashOperator

SILVER_READY_DATASET = Dataset("ecommerce://silver/ready")
GOLD_READY_DATASET = Dataset("ecommerce://gold/ready")

default_args = {
    "owner": "data-engineering",
    "depends_on_past": False,
    "email_on_failure": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=10),
}

ICEBERG_PACKAGES = ",".join([
    "org.apache.iceberg:iceberg-spark-runtime-3.5_2.12:1.5.2",
    "org.apache.iceberg:iceberg-aws-bundle:1.5.2",
    "org.apache.hadoop:hadoop-aws:3.3.4",
    "com.amazonaws:aws-java-sdk-bundle:1.12.262",
    "org.projectnessie.nessie-integrations:nessie-spark-extensions-3.5_2.12:0.77.1",
])

SPARK_SUBMIT = (
    "$SPARK_HOME/bin/spark-submit "
    "--master spark://spark-master:7077 "
    "--deploy-mode client "
    "--conf spark.driver.memory=2g "
    "--conf spark.executor.instances=1 "
    "--conf spark.cores.max=1 "
    "--conf spark.executor.memory=2g "
    "--conf spark.executor.memoryOverhead=1g "
    "--conf spark.executor.cores=1 "
    "--conf spark.sql.adaptive.enabled=true "
    "--conf spark.sql.shuffle.partitions=8 "
    "--conf spark.default.parallelism=2 "
    # Executors SIGSEGV'd (exit 134) on the dim_products write; trace pointed at Iceberg's shaded Arrow
    "--conf spark.sql.iceberg.vectorization.enabled=false "
    "--conf spark.network.timeout=600s "
    "--conf spark.executor.heartbeatInterval=60s "
    "--conf spark.pyspark.python=/opt/conda/bin/python "
    "--conf spark.pyspark.driver.python=python3 "
    f"--packages {ICEBERG_PACKAGES} "
    "--exclude-packages com.amazonaws:aws-java-sdk-bundle "
    "--jars /opt/spark-extra-jars/aws-java-sdk-bundle-1.12.262.jar "
)

with DAG(
    dag_id="dag_gold_refresh",
    default_args=default_args,
    description="Daily Gold layer aggregation for dashboards",
    schedule=[SILVER_READY_DATASET],
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["spark", "gold", "aggregation"],
) as dag:

    silver_to_gold = BashOperator(
        task_id="silver_to_gold",
        bash_command=f"{SPARK_SUBMIT} /opt/spark-jobs/silver_to_gold.py",
        outlets=[GOLD_READY_DATASET],
    )
