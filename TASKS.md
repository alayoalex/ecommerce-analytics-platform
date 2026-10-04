# Arquitectura completa (13 servicios Docker)

Browser → React (3000) → FastAPI (8000) → PostgreSQL (5433)
                                                ↓ (WAL/CDC)
                                            Debezium (8083)
                                                ↓
                                            Kafka (9092)
                                                ↓
                                            MinIO/S3 (raw/)
                                                ↓ (Airflow orquesta)
                                      Spark: raw → bronze → silver → gold
                                                ↓
                                      Nessie (catálogo Iceberg)
                                                ↓
                                      Streamlit (8501)

Frontend (React + Vite + TypeScript + Tailwind)

- 6 rutas: Login, Catalog, ProductDetail, Cart, Checkout, Dashboard
- Event tracking (clickstream): trackView, trackSearch, trackAddToCart, trackPurchase
- JWT auth con interceptors en Axios

Backend (FastAPI)

- 5 routers: auth, products, orders, cart, events
- Dual-write en eventos: escribe a PostgreSQL + Kafka simultáneamente
- JWT + bcrypt, SQLAlchemy async con asyncpg

PostgreSQL

- 10 tablas (users, products, orders, order_items, user_events, inventory_movements, etc.)
- WAL lógico habilitado + publicación CDC para Debezium
- 15+ índices, triggers de updated_at

Debezium CDC

- Conector PostgreSQL con pgoutput
- ExtractNewRecordState (solo publica el after, no el envelope completo)
- Topics: ecommerce.public.users, ecommerce.public.orders, etc.

Kafka + Zookeeper

- Topics por tabla CDC + topic directo user_events del dual-write

MinIO (S3)

- 6 buckets: raw/, bronze/, silver/, gold/, airflow-logs/, spark-events/

Spark (Master + 2 Workers)

- raw_to_bronze.py: flatten Debezium JSON, dedup por PK, particionado por día
- bronze_to_silver.py: SCD Type 2 en productos, joins (order_items + orders + products), dim_users, fact_user_events, fact_inventory
- silver_to_gold.py: 5 tablas KPI (fact_sales, fact_user_behavior, dim_products, agg_inventory_daily, agg_cohort_retention)

Nessie (Iceberg catalog)

- Catálogo REST para bronze/silver/gold ~~(IN_MEMORY)~~ → ahora JDBC2 persistente

Airflow (4 DAGs)

- dag_cdc_sync: cada hora, auto-registra el conector Debezium si no existe
- dag_medallion_transform: diario 02:00, raw→bronze→silver
- dag_gold_refresh: diario 04:00, silver→gold (espera con ExternalTaskSensor)
- dag_data_quality: diario 05:00, validaciones de row count y null ratio en Gold

Streamlit (4 dashboards)

- Sales Overview
- Conversion Funnel
- Inventory Health
- Customer Cohorts
- ~~Lee de PostgreSQL~~ → ahora lee de Gold Iceberg con fallback a PostgreSQL

Seed.py

- Carga datos de Instacart (Kaggle) en batches async de 5,000 rows
- Idempotente (ON CONFLICT DO NOTHING)

Patrones clave ya implementados

- Dual-write (eventos → Postgres + Kafka)
- CDC vía WAL lógico
- SCD Type 2 en dim_products_history
- Idempotencia en seed y Spark (createOrReplace)
- ExternalTaskSensor para encadenar DAGs
- Self-healing CDC (registro automático del conector)
- Medallion Architecture (raw → bronze → silver → gold)

# Próximos pasos

[X] Paso 1: Correr el seed.py

Poblar PostgreSQL con los datos de Instacart (~3M orders, 200K+ productos). Sin esto, nada funciona downstream.

[X] Paso 2: Verificar el pipeline CDC completo

PostgreSQL → Debezium → Kafka → MinIO (raw). Registrar el conector Debezium y confirmar que los topics de Kafka se están llenando.

[X] Paso 3: Correr el pipeline Spark (Medallion)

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
