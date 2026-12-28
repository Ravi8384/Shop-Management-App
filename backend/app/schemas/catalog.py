from decimal import Decimal
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.schemas.common import Money, ORMModel, Pct, Qty

Unit = Literal["piece", "meter", "roll", "box", "packet", "bundle"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Sku = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class CategoryIn(BaseModel):
    name: Name
    description: str = Field(default="", max_length=2000)
    is_active: bool = True


class CategoryOut(ORMModel):
    id: UUID
    name: str
    description: str
    is_active: bool
    product_count: int = 0


class BrandIn(BaseModel):
    name: Name
    is_active: bool = True


class BrandOut(ORMModel):
    id: UUID
    name: str
    is_active: bool


class VariantIn(BaseModel):
    """A variant is one sellable SKU. Size and colour are optional descriptors."""
    id: UUID | None = None  # set when updating an existing variant
    sku: Sku
    size: str = Field(default="", max_length=60)
    color: str = Field(default="", max_length=60)
    purchase_price: Money = Decimal("0")
    selling_price: Money
    mrp: Money = Decimal("0")
    opening_stock: Qty = Decimal("0")  # only used when the variant is created
    is_active: bool = True


class VariantOut(ORMModel):
    id: UUID
    sku: str
    size: str
    color: str
    purchase_price: Money
    selling_price: Money
    mrp: Money
    current_stock: Qty
    is_active: bool


class ProductIn(BaseModel):
    name: Name
    description: str = Field(default="", max_length=4000)
    category_id: UUID
    brand_id: UUID | None = None
    unit: Unit
    gst_percent: Pct
    min_stock: Qty = Decimal("0")
    warranty_months: int = Field(default=0, ge=0, le=120)
    is_active: bool = True
    variants: list[VariantIn] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_skus(self):
        skus = [v.sku.lower() for v in self.variants]
        if len(skus) != len(set(skus)):
            raise ValueError("Each variant needs a different SKU.")
        return self


class ProductUpdateIn(BaseModel):
    name: Name | None = None
    description: str | None = Field(default=None, max_length=4000)
    category_id: UUID | None = None
    brand_id: UUID | None = None
    unit: Unit | None = None
    gst_percent: Pct | None = None
    min_stock: Qty | None = None
    warranty_months: int | None = Field(default=None, ge=0, le=120)
    is_active: bool | None = None
    variants: list[VariantIn] | None = None  # existing variants (with id) are updated; new ones are added


class ProductListOut(BaseModel):
    id: UUID
    name: str
    category_id: UUID
    category_name: str
    brand_id: UUID | None
    brand_name: str | None
    unit: str
    gst_percent: Pct
    min_stock: Qty
    warranty_months: int = 0
    is_active: bool
    total_stock: Qty
    stock_status: Literal["in_stock", "low_stock", "out_of_stock"]
    primary_sku: str
    selling_price: Money
    variant_count: int


class ProductOut(BaseModel):
    id: UUID
    name: str
    description: str
    category_id: UUID
    category_name: str
    brand_id: UUID | None
    brand_name: str | None
    unit: str
    gst_percent: Pct
    min_stock: Qty
    warranty_months: int = 0
    is_active: bool
    total_stock: Qty
    stock_status: Literal["in_stock", "low_stock", "out_of_stock"]
    variants: list[VariantOut]
    created_at: datetime
