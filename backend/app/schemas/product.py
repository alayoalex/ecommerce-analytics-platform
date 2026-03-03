from datetime import datetime

from pydantic import BaseModel


class AisleResponse(BaseModel):
    aisle_id: int
    aisle: str

    model_config = {"from_attributes": True}


class DepartmentResponse(BaseModel):
    department_id: int
    department: str

    model_config = {"from_attributes": True}


class ProductResponse(BaseModel):
    product_id: int
    product_name: str
    aisle_id: int | None
    department_id: int | None
    price: float
    image_url: str | None
    description: str | None
    stock_quantity: int
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ProductDetail(ProductResponse):
    aisle: AisleResponse | None = None
    department: DepartmentResponse | None = None


class ProductListResponse(BaseModel):
    items: list[ProductResponse]
    total: int
    page: int
    page_size: int
