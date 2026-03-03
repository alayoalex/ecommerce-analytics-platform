from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.cart import CartItem
from app.models.product import Product
from app.schemas.cart import CartItemResponse, CartResponse


async def get_cart(db: AsyncSession, user_id: int) -> CartResponse:
    query = select(CartItem).where(CartItem.user_id == user_id)
    result = await db.execute(query)
    cart_items = result.scalars().all()

    items = []
    total_amount = 0.0
    for ci in cart_items:
        product = await db.get(Product, ci.product_id)
        price = float(product.price) if product else 0.0
        items.append(
            CartItemResponse(
                id=ci.id,
                product_id=ci.product_id,
                quantity=ci.quantity,
                product_name=product.product_name if product else None,
                unit_price=price,
            )
        )
        total_amount += price * ci.quantity

    return CartResponse(
        items=items,
        total_items=sum(i.quantity for i in items),
        total_amount=round(total_amount, 2),
    )


async def add_to_cart(db: AsyncSession, user_id: int, product_id: int, quantity: int) -> CartItem:
    # Check if item already in cart — upsert
    query = select(CartItem).where(CartItem.user_id == user_id, CartItem.product_id == product_id)
    result = await db.execute(query)
    existing = result.scalar_one_or_none()

    if existing:
        existing.quantity += quantity
        await db.flush()
        return existing

    cart_item = CartItem(user_id=user_id, product_id=product_id, quantity=quantity)
    db.add(cart_item)
    await db.flush()
    return cart_item


async def update_cart_item(db: AsyncSession, user_id: int, item_id: int, quantity: int) -> CartItem | None:
    query = select(CartItem).where(CartItem.id == item_id, CartItem.user_id == user_id)
    result = await db.execute(query)
    cart_item = result.scalar_one_or_none()

    if not cart_item:
        return None

    if quantity <= 0:
        await db.delete(cart_item)
        return None

    cart_item.quantity = quantity
    await db.flush()
    return cart_item


async def remove_from_cart(db: AsyncSession, user_id: int, item_id: int) -> bool:
    query = select(CartItem).where(CartItem.id == item_id, CartItem.user_id == user_id)
    result = await db.execute(query)
    cart_item = result.scalar_one_or_none()

    if not cart_item:
        return False

    await db.delete(cart_item)
    return True


async def clear_cart(db: AsyncSession, user_id: int) -> None:
    await db.execute(delete(CartItem).where(CartItem.user_id == user_id))
