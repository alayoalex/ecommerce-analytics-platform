### Propuesta 1: 🏪 E-Commerce Analytics Platform

**Dataset:** [Instacart Market Basket Analysis (Kaggle)](https://www.kaggle.com/datasets/psparks/instacart-market-basket-analysis)

tiene ~3M orders, 200K+ productos, datos de departamentos y pasillos.

**App Fullstack:** Tienda online con catálogo, carrito, checkout y tracking de eventos de usuario (clickstream).

**Flujo de datos:**
```
React (catálogo + carrito)
  → FastAPI (REST + JWT + event tracking)
    → PostgreSQL (users, products, orders, cart, user_events)
      → Debezium CDC → Kafka → MinIO (raw/)
        → Spark + Iceberg: Bronze → Silver → Gold
          → Airflow orquesta: hourly CDC, daily aggs, weekly features
            → Gold tables en Iceberg (fact_sales, funnel, cohorts)
              → Streamlit (Sales, Funnel, Inventory, Cohorts)
```

**Docker services:** 10 (incluye kafka, zookeeper, debezium)
**Complejidad:** Alta | **Tiempo:** 3-4 semanas
**Fortaleza:** Es el caso técnicamente más completo con CDC real-time.

## 1. Diagrama Mermaid — Arquitectura Completa

```mermaid
graph TB
    subgraph FRONTEND["🖥️ FRONTEND — React + Vite + TailwindCSS + Nginx"]
        F_CATALOG["📦 Catálogo Productos\nBúsqueda + Filtros"]
        F_CART["🛒 Carrito + Checkout"]
        F_DASH["📊 User Dashboard"]
        F_TRACK["👁️ Event Tracker\nclicks · views · conversions"]
    end

    subgraph BACKEND["⚡ BACKEND — FastAPI + Uvicorn + Python 3.12"]
        B_API["REST API\n/products /orders /users /cart"]
        B_AUTH["🔐 JWT Auth + Roles"]
        B_EVENTS["📡 POST /events\nClickstream Ingestion"]
        B_SEED["🌱 Seed: Instacart Dataset"]
    end

    subgraph POSTGRES["🐘 PostgreSQL 16"]
        PG_USERS["users · user_profiles"]
        PG_PRODUCTS["products · categories\ndepartments · aisles"]
        PG_ORDERS["orders · order_items"]
        PG_CART["cart_items"]
        PG_EVENTS["user_events\n(clickstream log)"]
        PG_INVENTORY["inventory_movements"]
    end

    subgraph CDC["📥 CDC LAYER"]
        DEBEZIUM["🔄 Debezium\nPostgreSQL Connector"]
        KAFKA["📬 Kafka\n+ Zookeeper"]
        SINK["Kafka Connect\nS3 Sink Connector"]
    end

    subgraph MINIO["🪣 MinIO — S3-Compatible Object Storage"]
        RAW["📁 s3://raw/\nCDC JSON snapshots"]
        BRONZE["📁 s3://bronze/\nDeduped + schema-enforced\n(Iceberg)"]
        SILVER["📁 s3://silver/\nJoined + cleansed + SCD2\n(Iceberg)"]
        GOLD["📁 s3://gold/\nAggregated + business-ready\n(Iceberg)"]
    end

    subgraph SPARK["⚙️ Apache Spark 3.5 + Iceberg + Nessie"]
        SM["Spark Master"]
        SW1["Worker 1"]
        SW2["Worker 2"]
        NESSIE["🌿 Nessie Catalog\nGit-like branching"]
        J1["Job: Raw→Bronze\ndedup · schema · partition"]
        J2["Job: Bronze→Silver\njoins · SCD2 · enrichment"]
        J3["Job: Silver→Gold\naggregations · KPIs"]
    end

    subgraph AIRFLOW["🎼 Apache Airflow 2.8"]
        D1["⏰ dag_cdc_sync\nHourly"]
        D2["⏰ dag_bronze_silver\nDaily 02:00"]
        D3["⏰ dag_gold_refresh\nDaily 04:00"]
        D4["⏰ dag_data_quality\nAfter transforms"]
    end

    subgraph GOLD_TABLES["🥇 GOLD LAYER"]
        FS["fact_sales\nventas × producto/día"]
        FF["fact_user_behavior\nfunnel: view→cart→buy"]
        DP["dim_products\nenriched + ratings"]
        AI["agg_inventory_daily\nstock levels · turnover"]
        AC["agg_cohort_retention\nretención · LTV"]
    end

    subgraph STREAMLIT["📊 Streamlit Dashboards"]
        DS["📈 Sales Overview\nRevenue · AOV · Top Products"]
        DF["🔄 Conversion Funnel\nDrop-off by stage"]
        DI["📦 Inventory Health\nAlerts · Turnover Rate"]
        DC["👥 Customer Cohorts\nRetention · LTV curves"]
    end

    %% Frontend → Backend
    F_CATALOG & F_CART & F_DASH --> B_API
    F_TRACK --> B_EVENTS

    %% Backend → PostgreSQL
    B_API --> POSTGRES
    B_EVENTS --> PG_EVENTS
    B_SEED -.->|"initial load"| POSTGRES

    %% PostgreSQL → CDC
    POSTGRES -->|"WAL stream"| DEBEZIUM
    DEBEZIUM --> KAFKA
    KAFKA --> SINK
    SINK --> RAW

    %% Medallion Processing
    RAW --> J1 --> BRONZE
    BRONZE --> J2 --> SILVER
    SILVER --> J3 --> GOLD

    %% Spark Cluster
    SM --- SW1 & SW2
    J1 & J2 & J3 -.-> SM
    NESSIE -.->|"catalog"| SM

    %% Airflow orchestrates
    D1 -.->|"trigger"| SINK
    D2 -.->|"trigger"| J1 & J2
    D3 -.->|"trigger"| J3
    D4 -.->|"validate"| SILVER

    %% Gold Tables
    GOLD --> FS & FF & DP & AI & AC

    %% Dashboards read Gold
    FS --> DS
    FF --> DF
    AI --> DI
    AC --> DC

    classDef fe fill:#3b82f6,stroke:#1e40af,color:#fff
    classDef be fill:#10b981,stroke:#047857,color:#fff
    classDef db fill:#f97316,stroke:#c2410c,color:#fff
    classDef cdc fill:#ef4444,stroke:#b91c1c,color:#fff
    classDef s3 fill:#6366f1,stroke:#4338ca,color:#fff
    classDef spark fill:#8b5cf6,stroke:#6d28d9,color:#fff
    classDef air fill:#ec4899,stroke:#be185d,color:#fff
    classDef gold fill:#f59e0b,stroke:#b45309,color:#000
    classDef dash fill:#06b6d4,stroke:#0e7490,color:#fff

    class F_CATALOG,F_CART,F_DASH,F_TRACK fe
    class B_API,B_AUTH,B_EVENTS,B_SEED be
    class PG_USERS,PG_PRODUCTS,PG_ORDERS,PG_CART,PG_EVENTS,PG_INVENTORY db
    class DEBEZIUM,KAFKA,SINK cdc
    class RAW,BRONZE,SILVER,GOLD s3
    class SM,SW1,SW2,NESSIE,J1,J2,J3 spark
    class D1,D2,D3,D4 air
    class FS,FF,DP,AI,AC gold
    class DS,DF,DI,DC dash
```

## 3. Estructura de Proyecto Propuesta

```
ecommerce-analytics-platform/
├── docker-compose.yml
├── .env                              # Variables de entorno
├── README.md
│
├── frontend/                         # 🖥️ React + Vite
│   ├── Dockerfile
│   ├── nginx.conf
│   ├── package.json
│   └── src/
│       ├── pages/          (Catalog, Cart, Checkout, Dashboard)
│       ├── components/     (ProductCard, CartWidget, EventTracker)
│       ├── hooks/          (useProducts, useCart, useAuth)
│       ├── services/       (api.ts, eventTracker.ts)
│       └── types/
│
├── backend/                          # ⚡ FastAPI
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py
│   │   ├── models/         (user, product, order, event)
│   │   ├── schemas/        (pydantic models)
│   │   ├── routers/        (products, orders, cart, events, auth)
│   │   ├── services/       (business logic)
│   │   ├── core/           (config, security, dependencies)
│   │   └── db/
│   │       ├── database.py
│   │       ├── init.sql    (schema + indexes)
│   │       └── seed.py     (Instacart dataset loader)
│   └── datasets/           (instacart CSVs go here)
│
├── infra/                            # 🔧 Infrastructure configs
│   └── debezium/
│       └── register-connector.json   (CDC connector config)
│
├── spark/                            # ⚙️ Spark Jobs
│   ├── conf/
│   │   └── spark-defaults.conf       (Iceberg + S3 + Nessie config)
│   └── jobs/
│       ├── raw_to_bronze.py
│       ├── bronze_to_silver.py
│       └── silver_to_gold.py
│
├── airflow/                          # 🎼 Airflow DAGs
│   ├── dags/
│   │   ├── dag_cdc_sync.py
│   │   ├── dag_medallion_transform.py
│   │   ├── dag_gold_refresh.py
│   │   └── dag_data_quality.py
│   └── plugins/
│
└── streamlit/                        # 📊 Dashboards
    ├── Dockerfile
    ├── requirements.txt
    ├── app.py                        (main multipage app)
    └── pages/
        ├── 01_sales_overview.py
        ├── 02_conversion_funnel.py
        ├── 03_inventory_health.py
        └── 04_customer_cohorts.py
```

---

## Cómo levantar el stack

Por defecto `docker compose up` levanta **solo el core**: frontend, backend y PostgreSQL.
El resto del pipeline vive detrás de *profiles* y se levanta bajo demanda.

```bash
# Core: frontend (3000) + backend (8000) + postgres (5433)
docker compose up -d

# Simulador de tráfico: catálogo una vez, luego órdenes/eventos/inventario "en goteo"
docker compose exec backend python db/seed.py bootstrap
docker compose exec backend python db/seed.py stream          # ~3 órdenes cada 5 s (Ctrl+C para parar)
docker compose exec backend python db/seed.py stream --orders-per-tick 10 --interval 1 --max-orders 2000
docker compose exec backend python db/seed.py reset --yes     # vacía lo transaccional, conserva el catálogo

# Servicios opcionales del pipeline
docker compose --profile streaming  up -d   # zookeeper, kafka, debezium
docker compose --profile lake       up -d   # minio, nessie
docker compose --profile spark      up -d   # spark master + workers
docker compose --profile airflow    up -d   # airflow
docker compose --profile dashboards up -d   # streamlit
docker compose --profile full       up -d   # todo
```

> **PostgreSQL escucha en el 5433** (dentro del contenedor y en el host), porque el
> 5432 del host suele estar ocupado por una instalación local de PostgreSQL.

---

## Puertos de Acceso

| Servicio | URL | Credenciales |
|---|---|---|
| Frontend (React) | `http://localhost:3000` | — |
| Backend (FastAPI) | `http://localhost:8000/docs` | — |
| PostgreSQL | `localhost:5433` | ecommerce / ecommerce |
| Kafka | `localhost:9092` | — |
| Debezium | `http://localhost:8083` | — |
| MinIO Console | `http://localhost:9001` | minioadmin / minioadmin |
| Spark Master UI | `http://localhost:8080` | — |
| Airflow | `http://localhost:8081` | admin / admin |
| Nessie | `http://localhost:19120` | — |
| Streamlit | `http://localhost:8501` | — |

---

# → http://localhost:3000      (React frontend)
# → http://localhost:8000/docs (FastAPI Swagger)
# → http://localhost:8082      (Airflow UI)
# → http://localhost:8501      (Streamlit dashboards)
# → http://localhost:9001      (MinIO console)
# → http://localhost:8080      (Spark Master UI)
