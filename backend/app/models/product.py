from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class Department(Base):
    __tablename__ = "departments"

    department_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    department: Mapped[str] = mapped_column(String(255), nullable=False)

    products: Mapped[list["Product"]] = relationship(back_populates="department_rel")


class Aisle(Base):
    __tablename__ = "aisles"

    aisle_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    aisle: Mapped[str] = mapped_column(String(255), nullable=False)

    products: Mapped[list["Product"]] = relationship(back_populates="aisle_rel")


class Product(Base):
    __tablename__ = "products"

    product_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_name: Mapped[str] = mapped_column(String(512), nullable=False)
    aisle_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("aisles.aisle_id"))
    department_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("departments.department_id"))
    price: Mapped[float] = mapped_column(Numeric(10, 2), default=0.00)
    image_url: Mapped[str | None] = mapped_column(String(512))
    description: Mapped[str | None] = mapped_column(Text)
    stock_quantity: Mapped[int] = mapped_column(Integer, default=100)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    aisle_rel: Mapped["Aisle | None"] = relationship(back_populates="products")
    department_rel: Mapped["Department | None"] = relationship(back_populates="products")
    order_items: Mapped[list["OrderItem"]] = relationship(back_populates="product")

from app.models.order import OrderItem  # noqa: E402, F811
