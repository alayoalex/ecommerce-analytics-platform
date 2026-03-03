from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.order import Order, OrderItem
from app.models.product import Product
from app.schemas.order import OrderCreate


async def get_orders(
    db: AsyncSession,
    user_id: int,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Order], int]:
    query = select(Order).where(Order.user_id == user_id).options(selectinload(Order.items))

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    query = query.order_by(Order.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)

    return result.scalars().unique().all(), total


async def get_order_by_id(db: AsyncSession, order_id: int, user_id: int) -> Order | None:
    query = (
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.order_id == order_id, Order.user_id == user_id)
    )
    result = await db.execute(query)
    return result.scalar_one_or_none()


async def create_order(db: AsyncSession, user_id: int, order_data: OrderCreate) -> Order:
    # Get next order_id (since we use Instacart IDs, we offset above their range)
    max_id_result = await db.execute(select(func.coalesce(func.max(Order.order_id), 3500000)))
    next_id = max_id_result.scalar() + 1

    order = Order(
        order_id=next_id,
        user_id=user_id,
        status="pending",
        total_amount=0,
    )
    db.add(order)
    await db.flush()

    total = 0.0
    for item_data in order_data.items:
        product = await db.get(Product, item_data.product_id)
        if not product:
            continue

        unit_price = float(product.price)
        order_item = OrderItem(
            order_id=order.order_id,
            product_id=item_data.product_id,
            quantity=item_data.quantity,
            unit_price=unit_price,
        )
        db.add(order_item)
        total += unit_price * item_data.quantity

    order.total_amount = total
    await db.flush()
    await db.refresh(order)

    return order
