"""
Seed / traffic simulator — replays the Instacart dataset into PostgreSQL *over time*.

Instead of loading millions of rows at once, this script behaves like a small
store with real customers: every few seconds a handful of orders "arrive" in the
operational database, together with the clickstream that led to them and the
inventory movements they cause. The rest of the platform reacts as it would in
production:

    seed.py ──► PostgreSQL (OLTP) ──► Debezium/Kafka ──► MinIO raw
            ──► Spark bronze → silver ──► gold ──► Streamlit dashboards
                 (processed in batches by Airflow, not row by row)

Commands (run from the backend container or from the project root):

    python db/seed.py bootstrap     # one-off: catalog (departments, aisles, products)
    python db/seed.py stream        # continuous: orders + events + inventory trickle in
    python db/seed.py reset         # wipe transactional tables (keeps the catalog)

Examples:

    # ~3 orders every 5 s, forever (Ctrl+C to stop)
    python db/seed.py stream

    # faster demo: ~10 orders/s for 2000 orders, then stop
    python db/seed.py stream --orders-per-tick 10 --interval 1 --max-orders 2000

    # start from a clean slate
    python db/seed.py reset --yes && python db/seed.py stream

    # history instead of "all today": signups and orders spread over the last 120 days
    # (gives the Gold cohort-retention table several cohort months to show)
    python db/seed.py stream --orders-per-tick 10 --interval 1 --max-orders 2000 --backfill-days 120

What one simulated order writes (one transaction per order, so Debezium sees a
steady trickle of small changes rather than one giant commit):
    users            (created the first time a customer shows up)
    orders           (inserted as 'pending', moved to 'completed' on the next tick,
                      which produces a CDC *update* event for Bronze to deduplicate)
    order_items
    user_events      (view -> click -> add_to_cart -> purchase, plus some searches)
    inventory_movements + products.stock_quantity  (sales, and automatic restocks)

Required CSV files in datasets/:
    aisles.csv, departments.csv, products.csv, orders.csv,
    order_products__prior.csv, order_products__train.csv
Download from: https://www.kaggle.com/datasets/psparks/instacart-market-basket-analysis
"""

import argparse
import asyncio
import json
import logging
import os
import random
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bcrypt as _bcrypt
import pandas as pd
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("seed")

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://ecommerce:ecommerce@localhost:5433/ecommerce")
DATASETS_DIR = Path(os.getenv("DATASETS_DIR", "/app/datasets"))

# Instacart user ids go up to 206209. Reserving that range in the users sequence
# keeps users registered through the app (SERIAL ids) from colliding with them.
MAX_INSTACART_USER_ID = 206_209

RESTOCK_THRESHOLD = 10
RESTOCK_QUANTITY = 100
SEARCH_PROBABILITY = 0.25  # chance that an order's session started with a search

TRANSACTIONAL_TABLES = "inventory_movements, user_events, cart_items, order_items, orders, user_profiles, users"


# ----------------------------------------------------------------------------
# Dataset helpers
# ----------------------------------------------------------------------------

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


def build_catalog(datasets_path: Path, rng: random.Random) -> dict[str, pd.DataFrame]:
    """Departments, aisles and products (with generated price, stock, image, description)."""
    departments_df = pd.read_csv(datasets_path / "departments.csv")
    aisles_df = pd.read_csv(datasets_path / "aisles.csv")
    products_df = pd.read_csv(datasets_path / "products.csv")

    products_df["price"] = [round(rng.uniform(0.99, 29.99), 2) for _ in range(len(products_df))]
    products_df["stock_quantity"] = [rng.randint(10, 100) for _ in range(len(products_df))]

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

    return {
        "departments": departments_df,
        "aisles": aisles_df,
        "products": products_df[[
            "product_id", "product_name", "aisle_id", "department_id",
            "price", "stock_quantity", "image_url", "description",
        ]],
    }


def build_order_pool(
    datasets_path: Path, pool_size: int, seed: int, exclude_ids: set[int]
) -> list[dict]:
    """Pick the orders that will be replayed, with their line items.

    Only a random sample (`pool_size`) is kept: the full order_products__prior.csv
    has 32M rows, which we scan in chunks and filter instead of loading whole.
    The sample is seeded, so re-running continues the same sequence and skips
    orders already present in the database.
    """
    orders = pd.read_csv(
        datasets_path / "orders.csv",
        usecols=["order_id", "user_id", "eval_set", "order_number", "order_dow",
                 "order_hour_of_day", "days_since_prior_order"],
    )
    orders = orders[orders["eval_set"].isin(["prior", "train"])]  # 'test' orders have no items
    orders = orders[~orders["order_id"].isin(exclude_ids)]
    orders = orders.sample(n=min(pool_size, len(orders)), random_state=seed)  # also shuffles
    wanted = set(orders["order_id"])
    logger.info(f"Order pool: {len(orders)} orders sampled — scanning line items...")

    items: dict[int, list[dict]] = {}
    for fname in ("order_products__prior.csv", "order_products__train.csv"):
        for chunk in pd.read_csv(datasets_path / fname, chunksize=2_000_000):
            chunk = chunk[chunk["order_id"].isin(wanted)]
            for oid, pid, pos, reordered in zip(
                chunk["order_id"], chunk["product_id"], chunk["add_to_cart_order"], chunk["reordered"]
            ):
                items.setdefault(int(oid), []).append(
                    {"product_id": int(pid), "add_to_cart_order": int(pos), "reordered": bool(reordered)}
                )

    pool = []
    for row in orders.itertuples(index=False):
        order_items = items.get(int(row.order_id))
        if not order_items:
            continue
        pool.append({
            "order_id": int(row.order_id),
            "user_id": int(row.user_id),
            "order_number": int(row.order_number),
            "order_dow": int(row.order_dow),
            "order_hour": int(row.order_hour_of_day),
            "days_since_prior": None if pd.isna(row.days_since_prior_order) else float(row.days_since_prior_order),
            "items": order_items,
        })
    return pool


# ----------------------------------------------------------------------------
# Database helpers
# ----------------------------------------------------------------------------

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


async def bootstrap_catalog(session: AsyncSession, seed: int) -> None:
    """Load departments / aisles / products once, and reserve the Instacart user-id range."""
    count = (await session.execute(text("SELECT COUNT(*) FROM products"))).scalar()
    if count:
        logger.info(f"Catalog already has {count} products — skipping bootstrap.")
    else:
        catalog = build_catalog(find_datasets_dir(), random.Random(seed))
        for table in ("departments", "aisles", "products"):
            logger.info(f"Inserting {table} ({len(catalog[table])} rows)...")
            await insert_dataframe(session, table, catalog[table])

    await session.execute(text(
        "SELECT setval('users_id_seq', GREATEST(:floor, (SELECT COALESCE(MAX(id), 1) FROM users)))"
    ), {"floor": MAX_INSTACART_USER_ID})
    await session.commit()


# ----------------------------------------------------------------------------
# Simulator
# ----------------------------------------------------------------------------

class Simulator:
    def __init__(self, session_maker: async_sessionmaker[AsyncSession], rng: random.Random,
                 backfill_days: int = 0):
        self.session_maker = session_maker
        self.rng = rng
        self.backfill_days = backfill_days
        # Hashing is slow by design; every simulated customer shares one hash.
        self.password_hash = _bcrypt.hashpw(b"password123", _bcrypt.gensalt()).decode("utf-8")
        self.products: dict[int, dict] = {}
        self.pending: list[int] = []  # orders inserted as 'pending', completed on the next tick
        self.sent = 0

    async def load_products(self) -> None:
        async with self.session_maker() as session:
            rows = await session.execute(text("SELECT product_id, product_name, price FROM products"))
            self.products = {r.product_id: {"name": r.product_name, "price": float(r.price)} for r in rows}
        if not self.products:
            raise RuntimeError("Catalog is empty — run `python db/seed.py bootstrap` first.")

    def _events_for(self, order: dict, items: list[dict], now: datetime) -> list[dict]:
        """Clickstream for one purchase: browsing happens in the minutes *before* the order."""
        session_id = uuid.uuid4().hex[:16]
        uid = order["user_id"]
        started = now - timedelta(seconds=self.rng.randint(60, 900))
        events: list[dict] = []

        def add(event_type: str, ts: datetime, product_id: int | None = None,
                url: str = "/", data: dict | None = None) -> None:
            events.append({
                "user_id": uid, "session_id": session_id, "event_type": event_type,
                "event_data": json.dumps(data or {}), "page_url": url,
                "product_id": product_id, "created_at": ts,
            })

        if self.rng.random() < SEARCH_PROBABILITY:
            first = self.products[items[0]["product_id"]]["name"]
            add("search", started, url="/search", data={"query": first.split()[0].lower()})

        span = max((now - started).total_seconds() - 5, 1)
        for i, it in enumerate(items):
            pid = it["product_id"]
            t = started + timedelta(seconds=span * (i + 1) / (len(items) + 1))
            add("view", t, pid, f"/products/{pid}")
            add("click", t + timedelta(seconds=1), pid, f"/products/{pid}")
            add("add_to_cart", t + timedelta(seconds=3), pid, f"/products/{pid}", {"quantity": it["quantity"]})
        for it in items:
            add("purchase", now, it["product_id"], "/checkout",
                {"order_id": order["order_id"], "quantity": it["quantity"]})
        return events

    def _signup_and_order_time(self, user_id: int) -> tuple[datetime, datetime]:
        """(signup time, time of this order).

        Without --backfill-days everything happens "now". With it, each customer gets a
        stable signup moment somewhere in the past N days (derived from the user id, so
        every one of their orders agrees on it), and each order lands between signup and
        now. That spreads users over several signup dates / cohort months, which a purely
        real-time stream can't do.
        """
        now = datetime.now(timezone.utc)
        if not self.backfill_days:
            return now, now
        signup = now - timedelta(days=self.backfill_days * random.Random(user_id).random())
        return signup, signup + (now - signup) * self.rng.random()

    async def insert_order(self, order: dict) -> bool:
        """Write one order and everything it causes, in a single transaction."""
        signup, now = self._signup_and_order_time(order["user_id"])
        items = []
        for it in order["items"]:
            product = self.products.get(it["product_id"])
            if product is None:
                continue
            items.append({
                **it,
                "order_id": order["order_id"],
                "quantity": self.rng.randint(1, 3),
                "unit_price": product["price"],
                "created_at": now,
            })
        if not items:
            return False
        total = round(sum(i["quantity"] * i["unit_price"] for i in items), 2)

        async with self.session_maker() as session:
            async with session.begin():
                await session.execute(text(
                    "INSERT INTO users (id, email, hashed_password, full_name, created_at, updated_at) "
                    "VALUES (:id, :email, :pw, :name, :signup, :signup) ON CONFLICT DO NOTHING"
                ), {"id": order["user_id"], "email": f"user_{order['user_id']}@example.com",
                    "pw": self.password_hash, "name": f"User {order['user_id']}", "signup": signup})

                await session.execute(text(
                    "INSERT INTO orders (order_id, user_id, order_number, order_dow, order_hour, "
                    "days_since_prior, status, total_amount, created_at, updated_at) "
                    "VALUES (:order_id, :user_id, :order_number, :order_dow, :order_hour, "
                    ":days_since_prior, 'pending', :total, :now, :now)"
                ), {**{k: order[k] for k in ("order_id", "user_id", "order_number", "order_dow",
                                             "order_hour", "days_since_prior")},
                    "total": total, "now": now})

                await session.execute(text(
                    "INSERT INTO order_items (order_id, product_id, add_to_cart_order, reordered, "
                    "quantity, unit_price, created_at) "
                    "VALUES (:order_id, :product_id, :add_to_cart_order, :reordered, "
                    ":quantity, :unit_price, :created_at)"
                ), items)

                await session.execute(text(
                    "INSERT INTO user_events (user_id, session_id, event_type, event_data, page_url, "
                    "product_id, created_at) VALUES (:user_id, :session_id, :event_type, "
                    "CAST(:event_data AS jsonb), :page_url, :product_id, :created_at)"
                ), self._events_for(order, items, now))

                sales = [{"product_id": i["product_id"], "quantity": i["quantity"],
                          "order_id": order["order_id"], "created_at": now} for i in items]
                await session.execute(text(
                    "INSERT INTO inventory_movements (product_id, movement_type, quantity, reference_id, created_at) "
                    "VALUES (:product_id, 'sale', :delta, :order_id, :created_at)"
                ), [{**s, "delta": -s["quantity"]} for s in sales])
                await session.execute(text(
                    "UPDATE products SET stock_quantity = GREATEST(stock_quantity - :quantity, 0) "
                    "WHERE product_id = :product_id"
                ), sales)
        return True

    async def complete_pending(self) -> int:
        """Second step of the order lifecycle: pending -> completed (a CDC update event)."""
        if not self.pending:
            return 0
        ids, self.pending = self.pending, []
        async with self.session_maker() as session:
            async with session.begin():
                await session.execute(
                    text("UPDATE orders SET status = 'completed' WHERE order_id = ANY(:ids)"), {"ids": ids}
                )
        return len(ids)

    async def restock(self) -> int:
        """Refill products that ran low, so the inventory dashboard shows dips and recoveries."""
        async with self.session_maker() as session:
            async with session.begin():
                result = await session.execute(text(
                    "WITH low AS (UPDATE products SET stock_quantity = stock_quantity + :qty "
                    "             WHERE stock_quantity < :threshold RETURNING product_id) "
                    "INSERT INTO inventory_movements (product_id, movement_type, quantity, notes) "
                    "SELECT product_id, 'restock', :qty, 'automatic restock' FROM low"
                ), {"qty": RESTOCK_QUANTITY, "threshold": RESTOCK_THRESHOLD})
                return result.rowcount

    async def run(self, pool: list[dict], per_tick: int, interval: float, max_orders: int) -> None:
        limit = min(max_orders, len(pool)) if max_orders else len(pool)
        logger.info(
            f"Streaming up to {limit} orders — ~{per_tick} every {interval:g}s. Ctrl+C to stop."
        )
        cursor, tick = 0, 0
        try:
            while cursor < limit:
                tick += 1
                completed = await self.complete_pending()

                # Traffic is bursty: between 1 and (2*per_tick - 1) orders, averaging per_tick.
                batch = pool[cursor : min(cursor + self.rng.randint(1, max(2 * per_tick - 1, 1)), limit)]
                cursor += len(batch)
                for order in batch:
                    if await self.insert_order(order):
                        self.pending.append(order["order_id"])
                        self.sent += 1
                restocked = await self.restock()

                logger.info(
                    f"tick {tick:>4}: +{len(batch)} orders, {completed} completed, "
                    f"{restocked} restocked  (total sent: {self.sent}/{limit})"
                )
                if cursor < limit:
                    await asyncio.sleep(interval)
        finally:
            # Also runs on Ctrl+C, so no order is left 'pending' forever.
            await self.complete_pending()
            logger.info(f"Stopped after {self.sent} orders.")


# ----------------------------------------------------------------------------
# Commands
# ----------------------------------------------------------------------------

async def cmd_bootstrap(session_maker: async_sessionmaker[AsyncSession], args: argparse.Namespace) -> None:
    async with session_maker() as session:
        await bootstrap_catalog(session, args.seed)
    logger.info("Bootstrap complete. Next: python db/seed.py stream")


async def cmd_stream(session_maker: async_sessionmaker[AsyncSession], args: argparse.Namespace) -> None:
    async with session_maker() as session:
        await bootstrap_catalog(session, args.seed)  # no-op if the catalog is already there
        existing = {r[0] for r in await session.execute(text("SELECT order_id FROM orders"))}

    pool = build_order_pool(find_datasets_dir(), args.pool, args.seed, existing)
    if not pool:
        logger.warning(
            "No orders left to replay (all sampled orders already exist). "
            "Run `python db/seed.py reset` or use a different --seed / larger --pool."
        )
        return

    sim = Simulator(session_maker, random.Random(args.seed), args.backfill_days)
    await sim.load_products()
    await sim.run(pool, args.orders_per_tick, args.interval, args.max_orders)


async def cmd_reset(session_maker: async_sessionmaker[AsyncSession], args: argparse.Namespace) -> None:
    if not args.yes and input(f"This empties: {TRANSACTIONAL_TABLES}. Type 'yes' to continue: ") != "yes":
        logger.info("Aborted.")
        return
    async with session_maker() as session:
        await session.execute(text(f"TRUNCATE {TRANSACTIONAL_TABLES} RESTART IDENTITY CASCADE"))
        await session.execute(text("UPDATE products SET stock_quantity = 10 + (product_id % 91)"))
        await session.commit()
    logger.info("Transactional tables emptied (catalog kept).")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simulate Instacart traffic flowing into the OLTP database.")
    parser.add_argument("--seed", type=int, default=42, help="random seed (same seed = same order sequence)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("bootstrap", help="load the product catalog (departments, aisles, products)")

    stream = sub.add_parser("stream", help="trickle orders, events and inventory movements into PostgreSQL")
    stream.add_argument("--orders-per-tick", type=int, default=3, help="average orders per tick (default 3)")
    stream.add_argument("--interval", type=float, default=5.0, help="seconds between ticks (default 5)")
    stream.add_argument("--max-orders", type=int, default=0, help="stop after N orders (0 = whole pool)")
    stream.add_argument("--pool", type=int, default=20_000, help="orders sampled from the dataset (default 20000)")
    stream.add_argument("--backfill-days", type=int, default=0,
                        help="spread customer signups and their orders over the past N days instead of "
                             "stamping everything 'now' (e.g. 120 gives several monthly cohorts)")

    reset = sub.add_parser("reset", help="empty users/orders/events/inventory; keep the catalog")
    reset.add_argument("--yes", action="store_true", help="skip the confirmation prompt")

    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    engine = create_async_engine(DATABASE_URL, echo=False)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        await {"bootstrap": cmd_bootstrap, "stream": cmd_stream, "reset": cmd_reset}[args.command](session_maker, args)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
