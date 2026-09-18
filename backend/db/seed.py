"""
Seed script — Load Instacart Market Basket Analysis dataset into PostgreSQL.

Usage:
    python -m backend.db.seed              (from project root)
    python seed.py                          (from backend/db/)

Required CSV files in datasets/ folder:
    - aisles.csv         (aisle_id, aisle)
    - departments.csv    (department_id, department)
    - products.csv       (product_id, product_name, aisle_id, department_id)
    - orders.csv         (order_id, user_id, eval_set, order_number, order_dow, order_hour_of_day, days_since_prior_order)
    - order_products__prior.csv  (order_id, product_id, add_to_cart_order, reordered)
    - order_products__train.csv  (order_id, product_id, add_to_cart_order, reordered)

Download from: https://www.kaggle.com/datasets/psparks/instacart-market-basket-analysis
"""

import asyncio
import logging
import os
import random
import sys
from pathlib import Path
import bcrypt as _bcrypt

import pandas as pd
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://ecommerce:ecommerce@localhost:5433/ecommerce")
DATASETS_DIR = Path(os.getenv("DATASETS_DIR", "/app/datasets"))


def find_datasets_dir() -> Path:
    """Locate the datasets directory, trying multiple paths."""
    candidates = [
        DATASETS_DIR,
        Path(__file__).parent.parent.parent / "datasets",
        Path("datasets"),
    ]
    for p in candidates:
        if p.exists() and any(p.glob("*.csv")):
            return p
    raise FileNotFoundError(f"No datasets directory with CSV files found. Tried: {[str(c) for c in candidates]}")


_OPENERS = (
    "an everyday favourite in our catalog.",
    "a reliable pick for the weekly shop.",
    "one of our most-added items.",
    "a quality choice at a fair price.",
)

_CLOSERS = (
    " Quality-checked before dispatch, with free returns within 30 days.",
    " Stocked fresh and dispatched the same day you order.",
    " Backed by our satisfaction guarantee on every order.",
)


def _build_description(product_id: int, product_name: str, aisle: str | None, dept: str | None) -> str:
    """Mirror of backend/db/populate_product_content.sql so re-seeding matches."""
    aisle = aisle if aisle not in (None, "missing", "other") else None
    dept = dept if dept not in (None, "missing", "other") else None

    if aisle and dept:
        placement = f" Found in the {aisle} aisle of our {dept} department."
    elif aisle:
        placement = f" Found in the {aisle} aisle."
    elif dept:
        placement = f" Part of our {dept} department."
    else:
        placement = ""

    return (
        f"{product_name} — {_OPENERS[product_id % 4]}"
        f"{placement}{_CLOSERS[product_id % 3]}"
    )


def transform_instacart_data(datasets_path: Path) -> dict[str, pd.DataFrame]:
    """Read Instacart CSVs and return DataFrames mapped to our database schema."""

    departments_df = pd.read_csv(datasets_path / "departments.csv")
    aisles_df = pd.read_csv(datasets_path / "aisles.csv")

    products_df = pd.read_csv(datasets_path / "products.csv")
    products_df["price"] = products_df["product_id"].apply(lambda pid: round(random.uniform(0.99, 29.99), 2))
    products_df["stock_quantity"] = products_df["product_id"].apply(lambda pid: random.randint(10, 100))

    # Catalog content the Instacart CSVs do not provide: a generated image served
    # by the backend, and a description composed from the aisle/department names.
    aisle_names = aisles_df.set_index("aisle_id")["aisle"].str.lower().to_dict()
    dept_names = departments_df.set_index("department_id")["department"].str.lower().to_dict()
    products_df["image_url"] = "/api/products/" + products_df["product_id"].astype(str) + "/image"
    products_df["description"] = [
        _build_description(pid, name, aisle_names.get(aid), dept_names.get(did))
        for pid, name, aid, did in zip(
            products_df["product_id"],
            products_df["product_name"],
            products_df["aisle_id"],
            products_df["department_id"],
        )
    ]

    orders_df = pd.read_csv(datasets_path / "orders.csv")
    orders_df = orders_df.rename(columns={
        "order_hour_of_day": "order_hour",
        "days_since_prior_order": "days_since_prior"
    })
    orders_df["status"] = "completed"  # Assuming all orders are completed for simplicity
    orders_df["total_amount"] = orders_df["eval_set"].apply(lambda x: random.randint(1, 5) if x == "prior" else random.randint(4, 15))  # Dummy total_amount based on eval_set
    users_df = pd.DataFrame({
        "id": orders_df["user_id"].unique(),
        "email": [f"user_{id}@example.com" for id in orders_df["user_id"].unique()],
        "hashed_password": _bcrypt.hashpw(b"password123", _bcrypt.gensalt()).decode("utf-8"),
        "full_name": [f"User {id}" for id in orders_df["user_id"].unique()]
    })

    order_items_df = pd.concat([
        pd.read_csv(datasets_path / "order_products__prior.csv"),
        pd.read_csv(datasets_path / "order_products__train.csv")
    ], ignore_index=True)
    # Look up unit_price from the products DataFrame so prices are consistent
    price_map = products_df.set_index("product_id")["price"]
    order_items_df["unit_price"] = order_items_df["product_id"].map(price_map).fillna(0.00)
    order_items_df["quantity"] = order_items_df["add_to_cart_order"].apply(lambda x: random.randint(1, 5))
    # asyncpg requires native Python bool, not numpy int64
    order_items_df["reordered"] = order_items_df["reordered"].astype(bool)

    return {
        "departments": departments_df,
        "aisles": aisles_df,
        "products": products_df[["product_id", "product_name", "aisle_id", "department_id", "price", "stock_quantity", "image_url", "description"]],
        "users": users_df,
        "orders": orders_df[["order_id", "user_id", "order_number", "order_dow", "order_hour", "days_since_prior", "status", "total_amount"]],
        "order_items": order_items_df[["order_id", "product_id", "add_to_cart_order", "reordered", "quantity", "unit_price"]],
    }


async def insert_dataframe(session: AsyncSession, table_name: str, df: pd.DataFrame, batch_size: int = 5000) -> None:
    """Insert a DataFrame into a PostgreSQL table in batches using raw SQL for performance."""
    if df.empty:
        logger.warning(f"Skipping {table_name}: DataFrame is empty")
        return

    columns = df.columns.tolist()
    col_str = ", ".join(columns)
    placeholders = ", ".join(f":{c}" for c in columns)
    insert_sql = text(f"INSERT INTO {table_name} ({col_str}) VALUES ({placeholders}) ON CONFLICT DO NOTHING")

    total = len(df)
    for start in range(0, total, batch_size):
        batch = df.iloc[start : start + batch_size]
        records = batch.where(pd.notnull(batch), None).to_dict("records")
        await session.execute(insert_sql, records)
        await session.commit()
        logger.info(f"  {table_name}: inserted {min(start + batch_size, total)}/{total} rows")


async def seed_database() -> None:
    """Main seed function: reads CSVs, transforms, and inserts into PostgreSQL."""
    logger.info("=" * 60)
    logger.info("E-Commerce Analytics — Database Seeder")
    logger.info("=" * 60)

    datasets_path = find_datasets_dir()
    logger.info(f"Using datasets from: {datasets_path}")

    # Transform Instacart data
    logger.info("Transforming Instacart data...")
    data = transform_instacart_data(datasets_path)

    # Connect to database
    engine = create_async_engine(DATABASE_URL, echo=False)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_maker() as session:
        # Check if data already exists
        result = await session.execute(text("SELECT COUNT(*) FROM products"))
        count = result.scalar()
        if count and count > 0:
            logger.info(f"Database already has {count} products — skipping seed.")
            return

        # Insert in dependency order
        insert_order = ["departments", "aisles", "products", "users", "orders", "order_items"]
        for table in insert_order:
            if table in data:
                logger.info(f"Inserting {table} ({len(data[table])} rows)...")
                await insert_dataframe(session, table, data[table])

    await engine.dispose()
    logger.info("=" * 60)
    logger.info("Seed complete!")
    logger.info("=" * 60)


if __name__ == "__main__":
    asyncio.run(seed_database())
