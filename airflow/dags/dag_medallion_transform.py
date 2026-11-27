"""
DAG: Medallion Transform — Daily at 02:00 UTC.

Chains: Raw→Bronze → Bronze→Silver (sequential dependency).
"""

from datetime import datetime, timedelta

from airflow import DAG
from airflow.datasets import Dataset
from airflow.operators.bash import BashOperator

SILVER_READY_DATASET = Dataset("ecommerce://silver/ready")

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
    # s3a:// reads (spark.read.json on raw CDC) need Hadoop S3A; 3.3.4 matches Spark 3.5's Hadoop
    "org.apache.hadoop:hadoop-aws:3.3.4",
    "com.amazonaws:aws-java-sdk-bundle:1.12.262",
    "org.projectnessie.nessie-integrations:nessie-spark-extensions-3.5_2.12:0.77.1",
])

SPARK_SUBMIT = (
    "$SPARK_HOME/bin/spark-submit "
    "--master spark://spark-master:7077 "
    "--deploy-mode client "
    "--conf spark.driver.memory=2g "
    "--conf spark.executor.memory=2g "
    "--conf spark.pyspark.python=/opt/conda/bin/python "
    "--conf spark.pyspark.driver.python=python3 "
    f"--packages {ICEBERG_PACKAGES} "
    # 280MB jar is mounted locally (airflow/jars) because Maven downloads of it kept failing
    "--exclude-packages com.amazonaws:aws-java-sdk-bundle "
    "--jars /opt/spark-extra-jars/aws-java-sdk-bundle-1.12.262.jar "
)

with DAG(
    dag_id="dag_medallion_transform",
    default_args=default_args,
    description="Daily medallion pipeline: Raw→Bronze→Silver",
    schedule_interval="0 2 * * *",
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["spark", "medallion", "etl"],
) as dag:

    raw_to_bronze = BashOperator(
        task_id="raw_to_bronze",
        bash_command=f"{SPARK_SUBMIT} /opt/spark-jobs/raw_to_bronze.py",
    )

    bronze_to_silver = BashOperator(
        task_id="bronze_to_silver",
        bash_command=f"{SPARK_SUBMIT} /opt/spark-jobs/bronze_to_silver.py",
        outlets=[SILVER_READY_DATASET],
    )

    raw_to_bronze >> bronze_to_silver
