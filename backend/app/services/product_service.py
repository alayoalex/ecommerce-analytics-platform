from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.product import Aisle, Department, Product


async def get_products(
    db: AsyncSession,
    page: int = 1,
    page_size: int = 20,
    department_id: int | None = None,
    aisle_id: int | None = None,
    search: str | None = None,
) -> tuple[list[Product], int]:
    query = select(Product).where(Product.is_active == True)

    if department_id:
        query = query.where(Product.department_id == department_id)
    if aisle_id:
        query = query.where(Product.aisle_id == aisle_id)
    if search:
        query = query.where(Product.product_name.ilike(f"%{search}%"))

    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    # Paginate
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)

    return result.scalars().all(), total


async def get_product_by_id(db: AsyncSession, product_id: int) -> Product | None:
    query = (
        select(Product)
        .options(selectinload(Product.aisle_rel), selectinload(Product.department_rel))
        .where(Product.product_id == product_id)
    )
    result = await db.execute(query)
    return result.scalar_one_or_none()


async def get_departments(db: AsyncSession) -> list[Department]:
    result = await db.execute(select(Department).order_by(Department.department))
    return result.scalars().all()


async def get_aisles(db: AsyncSession, department_id: int | None = None) -> list[Aisle]:
    query = select(Aisle).order_by(Aisle.aisle)
    # Aisles don't have a direct department FK in Instacart schema,
    # but we can filter via products if needed
    result = await db.execute(query)
    return result.scalars().all()
