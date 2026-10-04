# Estado actual

Stack core: Frontend (React + Vite + Tailwind, Nginx) → Backend (FastAPI + JWT) → PostgreSQL 16.

El data pipeline (CDC, Spark, Iceberg, Airflow, Streamlit) se eliminó del repo en `7fca129`. Sigue en el historial de git si hace falta consultarlo.

## Frontend

- Rutas: Login, Catalog, ProductDetail, Cart, Checkout, Dashboard
- Contextos de autenticación y carrito (`AuthContext`, `CartContext`)
- Tracking de eventos (clickstream): view, search, add_to_cart
- JWT con interceptores en Axios; en 401 redirige a login

## Backend (FastAPI)

- Routers: auth, products, orders, cart, events
- Eventos persistidos en PostgreSQL (`user_events`)
- JWT + bcrypt, SQLAlchemy async con asyncpg
- `/health` y documentación en `/docs`

## PostgreSQL

- Esquema en `backend/db/init.sql`: users, products, departments, aisles, orders, order_items, cart_items, user_events, inventory_movements
- Índices y trigger de `updated_at`
- Se ejecuta solo al crear el volumen `postgres_data`

## Ingesta inicial

- `backend/db/seed.py`: carga el dataset de Instacart (Kaggle) en lotes de 5.000 filas
- Idempotente: si ya hay productos, no carga nada
- Genera contenido de catálogo (descripciones e imágenes) igual que `backend/db/populate_product_content.sql`

## Despliegue

- Local: `docker compose up -d`
- Producción: `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`, detrás de Caddy en `ecommerce.mizpa.io`

# Próximos pasos

[ ] Descargar el dataset de Instacart y copiar los CSV a `datasets/`
[ ] Ejecutar el seed: `docker compose exec backend python db/seed.py`
[ ] Verificar el catálogo y el flujo de compra en `https://ecommerce.mizpa.io`
[ ] Cambiar las credenciales por defecto de PostgreSQL antes de exponer más servicios
