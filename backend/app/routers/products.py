from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db
from app.schemas.product import (
    AisleResponse,
    DepartmentResponse,
    ProductDetail,
    ProductListResponse,
    ProductResponse,
)
from app.services import product_service
from app.services.product_image import render_product_svg

router = APIRouter(prefix="/products", tags=["Products"])


@router.get("", response_model=ProductListResponse)
async def list_products(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    department_id: int | None = None,
    aisle_id: int | None = None,
    search: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    products, total = await product_service.get_products(
        db, page=page, page_size=page_size, department_id=department_id, aisle_id=aisle_id, search=search
    )
    return ProductListResponse(
        items=[ProductResponse.model_validate(p) for p in products],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/departments", response_model=list[DepartmentResponse])
async def list_departments(db: AsyncSession = Depends(get_db)):
    departments = await product_service.get_departments(db)
    return [DepartmentResponse.model_validate(d) for d in departments]


@router.get("/aisles", response_model=list[AisleResponse])
async def list_aisles(db: AsyncSession = Depends(get_db)):
    aisles = await product_service.get_aisles(db)
    return [AisleResponse.model_validate(a) for a in aisles]


@router.get("/{product_id}", response_model=ProductDetail)
async def get_product(product_id: int, db: AsyncSession = Depends(get_db)):
    product = await product_service.get_product_by_id(db, product_id)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    detail = ProductDetail.model_validate(product)
    if product.aisle_rel:
        detail.aisle = AisleResponse.model_validate(product.aisle_rel)
    if product.department_rel:
        detail.department = DepartmentResponse.model_validate(product.department_rel)
    return detail


@router.get("/{product_id}/image", include_in_schema=False)
async def get_product_image(product_id: int, db: AsyncSession = Depends(get_db)):
    """Deterministic generated placeholder image for a product."""
    product = await product_service.get_product_by_id(db, product_id)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    svg = render_product_svg(product.product_id, product.product_name, product.department_id)
    return Response(
        content=svg,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )
