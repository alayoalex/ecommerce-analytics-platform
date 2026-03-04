# Próximos pasos

Paso 1: Correr el seed.py

Poblar PostgreSQL con los datos de Instacart (~3M orders, 200K+ productos). Sin esto, nada funciona downstream.

Paso 2: Verificar el pipeline CDC completo

PostgreSQL → Debezium → Kafka → MinIO (raw). Registrar el conector Debezium y confirmar que los topics de Kafka se están llenando.

Paso 3: Correr el pipeline Spark (Medallion)

raw → bronze → silver → gold. Esto poblará las tablas Iceberg y activará el badge verde en Streamlit.

Paso 4: Entender cada componente de la arquitectura

Los 10 que listaste en tu TODO — Frontend, Backend, Database, Debezium, Spark, MinIO, Nessie, Airflow, Kafka, Streamlit. Ir uno por uno
entendiendo el "por qué" detrás de cada decisión.

Paso 5: Practicar los patrones de Data Engineering

1. Star/Snowflake schemas — analizar cómo el modelo silver/gold implementa esto
2. Slowly Changing Dimensions — ya tienes SCD2 en dim_products_history, estudiarlo
3. Late-arriving data — crear escenarios donde órdenes llegan tarde y ver cómo impacta el pipeline
4. Idempotencia — entender por qué ON CONFLICT DO NOTHING y createOrReplace son críticos
5. Data quality checks — el DAG dag_data_quality.py ya existe, analizarlo
6. Backfill strategies — cómo reprocesar datos históricos sin romper el pipeline
