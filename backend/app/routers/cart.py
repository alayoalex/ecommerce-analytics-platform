from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.cart import CartItemAdd, CartItemUpdate, CartResponse
from app.services import cart_service

router = APIRouter(prefix="/cart", tags=["Cart"])


@router.get("", response_model=CartResponse)
async def get_cart(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await cart_service.get_cart(db, user_id=current_user.id)


@router.post("", status_code=status.HTTP_201_CREATED)
async def add_to_cart(
    item: CartItemAdd,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cart_item = await cart_service.add_to_cart(db, user_id=current_user.id, product_id=item.product_id, quantity=item.quantity)
    return {"message": "Item added to cart", "item_id": cart_item.id}


@router.put("/{item_id}")
async def update_cart_item(
    item_id: int,
    item: CartItemUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await cart_service.update_cart_item(db, user_id=current_user.id, item_id=item_id, quantity=item.quantity)
    if result is None and item.quantity > 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart item not found")
    return {"message": "Cart updated"}


@router.delete("/{item_id}")
async def remove_from_cart(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    removed = await cart_service.remove_from_cart(db, user_id=current_user.id, item_id=item_id)
    if not removed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart item not found")
    return {"message": "Item removed from cart"}


@router.delete("")
async def clear_cart(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await cart_service.clear_cart(db, user_id=current_user.id)
    return {"message": "Cart cleared"}
