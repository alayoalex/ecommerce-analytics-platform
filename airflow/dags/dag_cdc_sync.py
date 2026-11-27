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


def _check_connector(name: str) -> None:
    """Verify a Kafka Connect connector is running."""
    import requests

    response = requests.get(f"http://debezium:8083/connectors/{name}/status")
    status = response.json()
    connector_state = status.get("connector", {}).get("state", "UNKNOWN")

    if connector_state != "RUNNING":
        raise Exception(f"{name} is {connector_state}, expected RUNNING")

    tasks = status.get("tasks", [])
    for task in tasks:
        if task.get("state") != "RUNNING":
            raise Exception(f"{name} task {task.get('id')} is {task.get('state')}")

    print(f"{name} healthy: {connector_state}, {len(tasks)} task(s) running")


def check_connector_status(**kwargs):
    """Verify Debezium CDC connector is running."""
    _check_connector("ecommerce-postgres-connector")


def check_s3_sink_status(**kwargs):
    """Verify S3 Sink connector is running."""
    _check_connector("s3-sink-connector")


KAFKA_CONNECT_URL = "http://debezium:8083"

CDC_CONNECTOR_CONFIG = {
    "name": "ecommerce-postgres-connector",
    "config": {
        "connector.class": "io.debezium.connector.postgresql.PostgresConnector",
        "database.hostname": "postgres",
        "database.port": "5433",
        "database.user": "ecommerce",
        "database.password": "ecommerce",
        "database.dbname": "ecommerce",
        "database.server.name": "ecommerce",
        "table.include.list": "public.users,public.products,public.orders,public.order_items,public.user_events,public.inventory_movements",
        "plugin.name": "pgoutput",
        # NUMERIC columns (price, unit_price, total_amount) are base64 bytes by default
        # ("precise" mode); Spark then reads them as strings and every revenue turns to null.
        "decimal.handling.mode": "double",
        "slot.name": "debezium_slot",
        "publication.name": "dbz_publication",
        "topic.prefix": "ecommerce",
        "transforms": "unwrap",
        "transforms.unwrap.type": "io.debezium.transforms.ExtractNewRecordState",
    },
}

S3_SINK_CONNECTOR_CONFIG = {
    "name": "s3-sink-connector",
    "config": {
        "connector.class": "io.confluent.connect.s3.S3SinkConnector",
        "tasks.max": "1",
        "topics.regex": "ecommerce\\.public\\.(.*)",
        "s3.bucket.name": "raw",
        "s3.region": "us-east-1",
        "store.url": "http://minio:9000",
        "s3.part.size": "5242880",
        "storage.class": "io.confluent.connect.s3.storage.S3Storage",
        "format.class": "io.confluent.connect.s3.format.json.JsonFormat",
        "key.converter": "org.apache.kafka.connect.json.JsonConverter",
        "key.converter.schemas.enable": "false",
        "value.converter": "org.apache.kafka.connect.json.JsonConverter",
        "value.converter.schemas.enable": "false",
        "partitioner.class": "io.confluent.connect.storage.partitioner.DefaultPartitioner",
        "flush.size": "1000",
        # wall-clock commit; rotate.interval.ms is ignored with DefaultPartitioner,
        # so tables under flush.size (1000) rows were never written to MinIO
        "rotate.schedule.interval.ms": "60000",
        "timezone": "UTC",
    },
}


def _register_connector(name: str, config: dict) -> None:
    """Register a Kafka Connect connector via REST API if it doesn't exist."""
    import requests

    connectors = requests.get(f"{KAFKA_CONNECT_URL}/connectors").json()
    if name in connectors:
        print(f"Connector '{name}' already registered.")
        return

    response = requests.post(
        f"{KAFKA_CONNECT_URL}/connectors",
        json=config,
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()
    print(f"Connector '{name}' registered: {response.status_code}")


def register_connector_if_missing(**kwargs):
    """Register the Debezium CDC source connector if it doesn't exist."""
    _register_connector("ecommerce-postgres-connector", CDC_CONNECTOR_CONFIG)


def register_s3_sink_if_missing(**kwargs):
    """Register the S3 Sink connector if it doesn't exist."""
    _register_connector("s3-sink-connector", S3_SINK_CONNECTOR_CONFIG)


with DAG(
    dag_id="dag_cdc_sync",
    default_args=default_args,
    description="Hourly CDC pipeline health check and connector management",
    schedule_interval="@hourly",
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["cdc", "kafka", "debezium"],
) as dag:

    register_cdc = PythonOperator(
        task_id="register_cdc_connector",
        python_callable=register_connector_if_missing,
    )

    register_s3 = PythonOperator(
        task_id="register_s3_sink",
        python_callable=register_s3_sink_if_missing,
    )

    check_cdc = PythonOperator(
        task_id="check_cdc_health",
        python_callable=check_connector_status,
    )

    check_s3 = PythonOperator(
        task_id="check_s3_sink_health",
        python_callable=check_s3_sink_status,
    )

    register_cdc >> check_cdc >> register_s3 >> check_s3
