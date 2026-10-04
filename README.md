# 🏪 E-Commerce Analytics Platform

Tienda online fullstack sobre el dataset [Instacart Market Basket Analysis (Kaggle)](https://www.kaggle.com/datasets/psparks/instacart-market-basket-analysis): catálogo, búsqueda, carrito, checkout y tracking de eventos de usuario (clickstream).

## Arquitectura

```mermaid
graph LR
    B["🌐 Navegador"] --> F["🖥️ Frontend<br/>React + Vite + Tailwind<br/>Nginx :3000"]
    F -- "/api" --> A["⚡ Backend<br/>FastAPI + JWT<br/>:8000"]
    A --> P[("🐘 PostgreSQL 16<br/>:5433")]
```

- **Frontend**: React + Vite + TypeScript + Tailwind, servido por Nginx. Nginx reenvía `/api` al backend.
- **Backend**: FastAPI con SQLAlchemy async (asyncpg), autenticación JWT y endpoints de productos, carrito, pedidos y eventos.
- **PostgreSQL**: usuarios, productos, departamentos/pasillos, pedidos, carrito y eventos de usuario.

## Estructura

```
backend/
├── app/            FastAPI (routers, services, models, schemas, core)
└── db/
    ├── init.sql                      esquema (se ejecuta al crear el volumen de Postgres)
    ├── seed.py                       carga inicial desde los CSV de Instacart
    └── populate_product_content.sql  contenido de catálogo (descripciones, imágenes)
frontend/           React + Vite
datasets/           CSV de Instacart (no versionado)
```

## Levantar en local

```bash
docker compose up -d
```

Frontend en `http://localhost:3000`, API en `http://localhost:8000/docs`.

## Carga inicial de datos

1. Descargar el dataset de Instacart desde Kaggle.
2. Copiar a `datasets/` estos CSV: `aisles.csv`, `departments.csv`, `products.csv`, `orders.csv`, `order_products__prior.csv` y `order_products__train.csv`.
3. Ejecutar el seed dentro del contenedor del backend:

```bash
docker compose exec backend python db/seed.py
```

El seed es idempotente: si ya hay productos en la base, no vuelve a cargar nada.

## Despliegue

El despliegue usa el overlay `docker-compose.prod.yml`, que conecta el frontend a la red `mizpa-network` para que Caddy lo sirva en su dominio. Requiere un archivo `.env` con `JWT_SECRET` (ver `.env.example`).

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

Los dominios se configuran en el proyecto `caddy-reverse-proxy`, no aquí.

## Puertos

| Servicio | URL | Credenciales |
|---|---|---|
| Frontend | `http://localhost:3000` | — |
| Backend (Swagger) | `http://localhost:8000/docs` | — |
| PostgreSQL | `localhost:5433` | ecommerce / ecommerce |

> PostgreSQL escucha en el **5433**, dentro del contenedor y en el host, porque el 5432 suele estar ocupado por una instalación local.
