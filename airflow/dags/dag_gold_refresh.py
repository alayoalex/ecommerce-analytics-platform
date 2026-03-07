"""
DAG: Gold Refresh — Daily at 04:00 UTC (after Silver completes).

Aggregates Silver layer into Gold KPI tables for dashboard consumption.
"""

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.sensors.external_task import ExternalTaskSensor

default_args = {
    "owner": "data-engineering",
    "depends_on_past": False,
    "email_on_failure": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=10),
}

ICEBERG_PACKAGES = ",".join([
    "org.apache.iceberg:iceberg-spark-runtime-3.5_2.12:1.5.2",
    "org.projectnessie.nessie-integrations:nessie-spark-extensions-3.5_2.12:0.77.1",
    "org.apache.hadoop:hadoop-aws:3.3.4",
    "software.amazon.awssdk:bundle:2.24.8",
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
)

with DAG(
    dag_id="dag_gold_refresh",
    default_args=default_args,
    description="Daily Gold layer aggregation for dashboards",
    schedule_interval="0 4 * * *",
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["spark", "gold", "aggregation"],
) as dag:

    # Wait for medallion transform to complete
    wait_for_silver = ExternalTaskSensor(
        task_id="wait_for_silver",
        external_dag_id="dag_medallion_transform",
        external_task_id="bronze_to_silver",
        timeout=3600,
        poke_interval=60,
        mode="reschedule",
    )

    silver_to_gold = BashOperator(
        task_id="silver_to_gold",
        bash_command=f"{SPARK_SUBMIT} /opt/spark-jobs/silver_to_gold.py",
    )

    wait_for_silver >> silver_to_gold
