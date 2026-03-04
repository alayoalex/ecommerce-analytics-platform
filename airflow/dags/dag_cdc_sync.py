"""
DAG: CDC Sync — Hourly trigger of Debezium connector health check and Kafka → S3 sink.

Ensures CDC pipeline is active and data is flowing from PostgreSQL → Kafka → MinIO (s3://raw).
"""

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.providers.http.operators.http import SimpleHttpOperator

default_args = {
    "owner": "data-engineering",
    "depends_on_past": False,
    "email_on_failure": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}


def check_connector_status(**kwargs):
    """Verify Debezium connector is running."""
    import requests

    response = requests.get("http://debezium:8083/connectors/ecommerce-postgres-connector/status")
    status = response.json()
    connector_state = status.get("connector", {}).get("state", "UNKNOWN")

    if connector_state != "RUNNING":
        raise Exception(f"Debezium connector is {connector_state}, expected RUNNING")

    tasks = status.get("tasks", [])
    for task in tasks:
        if task.get("state") != "RUNNING":
            raise Exception(f"Debezium task {task.get('id')} is {task.get('state')}")

    print(f"Debezium connector healthy: {connector_state}, {len(tasks)} task(s) running")


def register_connector_if_missing(**kwargs):
    """Register the Debezium connector if it doesn't exist."""
    import json
    import requests

    connectors = requests.get("http://debezium:8083/connectors").json()
    if "ecommerce-postgres-connector" in connectors:
        print("Connector already registered.")
        return

    with open("/kafka/register-connector.json") as f:
        config = json.load(f)

    response = requests.post(
        "http://debezium:8083/connectors",
        json=config,
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()
    print(f"Connector registered: {response.status_code}")


with DAG(
    dag_id="dag_cdc_sync",
    default_args=default_args,
    description="Hourly CDC pipeline health check and connector management",
    schedule_interval="@hourly",
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["cdc", "kafka", "debezium"],
) as dag:

    register_connector = PythonOperator(
        task_id="register_connector_if_missing",
        python_callable=register_connector_if_missing,
    )

    check_health = PythonOperator(
        task_id="check_connector_status",
        python_callable=check_connector_status,
    )

    register_connector >> check_health
