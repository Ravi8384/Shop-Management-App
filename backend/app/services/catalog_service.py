from decimal import Decimal
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.models.catalog import Brand, Category, Product, ProductVariant, StockMovement
from app.schemas.catalog import BrandIn, CategoryIn, ProductIn, ProductUpdateIn, VariantIn
from app.services.common import audit, dec, ensure_unique, get_or_404, get_settings, ordered, paginate
from app.services.inventory_service import StockChange, apply_stock_changes, stock_status


# ---- categories and brands ---------------------------------------------------

def list_categories(db: Session, q: str | None = None, active: bool | None = None):
    product_count = (
        select(Product.category_id, func.count(Product.id).label("n")).group_by(Product.category_id).subquery()
    )
    stmt = (
        select(Category, func.coalesce(product_count.c.n, 0))
        .outerjoin(product_count, product_count.c.category_id == Category.id)
        .order_by(Category.name)
    )
    if q:
        stmt = stmt.where(Category.name.ilike(f"%{q}%"))
    if active is not None:
        stmt = stmt.where(Category.is_active == active)
    return db.execute(stmt).all()


def save_category(db: Session, category: Category | None, data: CategoryIn, user_id) -> Category:
    ensure_unique(db, Category, Category.name, data.name, "A category with this name already exists.",
                  exclude_id=category.id if category else None, field="name")
    if category is None:
        category = Category()
        db.add(category)
    category.name = data.name
    category.description = data.description
    category.is_active = data.is_active
    db.flush()
    audit(db, user_id, "save", "category", category.id, {"name": data.name})
    db.commit()
    return category


def list_brands(db: Session, q: str | None = None):
    stmt = select(Brand).order_by(Brand.name)
    if q:
        stmt = stmt.where(Brand.name.ilike(f"%{q}%"))
    return db.execute(stmt).scalars().all()


def save_brand(db: Session, brand: Brand | None, data: BrandIn, user_id) -> Brand:
    ensure_unique(db, Brand, Brand.name, data.name, "A brand with this name already exists.",
                  exclude_id=brand.id if brand else None, field="name")
    if brand is None:
        brand = Brand()
        db.add(brand)
    brand.name = data.name
    brand.is_active = data.is_active
    db.flush()
    audit(db, user_id, "save", "brand", brand.id, {"name": data.name})
    db.commit()
    return brand


# ---- products ----------------------------------------------------------------

def _aggregates() -> Select:
    """Per-product stock and price figures, used by the list filters and sorting."""
    return (
        select(
            ProductVariant.product_id.label("pid"),
            func.coalesce(func.sum(ProductVariant.current_stock), 0).label("total_stock"),
            func.min(ProductVariant.selling_price).label("min_price"),
            func.count(ProductVariant.id).label("variant_count"),
            func.min(ProductVariant.sku).label("primary_sku"),
        )
        .group_by(ProductVariant.product_id)
        .subquery("agg")
    )


def _product_base(agg):
    return (
        select(Product, Category.name, Brand.name, agg.c.total_stock, agg.c.min_price,
               agg.c.variant_count, agg.c.primary_sku)
        .join(Category, Category.id == Product.category_id)
        .outerjoin(Brand, Brand.id == Product.brand_id)
        .outerjoin(agg, agg.c.pid == Product.id)
    )


def list_products(db: Session, *, q=None, category_id=None, brand_id=None, stock_state=None,
                  active=None, sort=None, order=None, page=1, page_size=25):
    agg = _aggregates()
    stmt = _product_base(agg)
    total_stock = func.coalesce(agg.c.total_stock, 0)
    if q:
        like = f"%{q}%"
        matching_sku = select(ProductVariant.product_id).where(ProductVariant.sku.ilike(like))
        stmt = stmt.where((Product.name.ilike(like)) | (Product.id.in_(matching_sku))
                          | (Brand.name.ilike(like)))
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    if brand_id:
        stmt = stmt.where(Product.brand_id == brand_id)
    if active is not None:
        stmt = stmt.where(Product.is_active == active)
    if stock_state == "out_of_stock":
        stmt = stmt.where(total_stock <= 0)
    elif stock_state == "low_stock":
        stmt = stmt.where((total_stock > 0) & (total_stock <= Product.min_stock))
    elif stock_state == "in_stock":
        stmt = stmt.where(total_stock > Product.min_stock)
    sort_map = {"name": Product.name, "price": agg.c.min_price, "stock": total_stock}
    stmt = ordered(stmt, sort_map, sort, order, Product.name)
    rows, total = paginate(db, stmt, page, page_size)
    items = [_list_row(r) for r in rows]
    return items, total


def _list_row(row) -> dict:
    product, category_name, brand_name, total, min_price, variant_count, primary_sku = row
    total = dec(total)
    return {
        "id": product.id, "name": product.name,
        "category_id": product.category_id, "category_name": category_name,
        "brand_id": product.brand_id, "brand_name": brand_name,
        "unit": product.unit, "gst_percent": product.gst_percent, "min_stock": product.min_stock,
        "warranty_months": product.warranty_months,
        "is_active": product.is_active, "total_stock": total,
        "stock_status": stock_status(total, product.min_stock),
        "primary_sku": primary_sku or "", "selling_price": min_price or Decimal("0"),
        "variant_count": variant_count or 0,
    }


def get_product(db: Session, product_id: UUID) -> dict:
    row = db.execute(_product_base(_aggregates()).where(Product.id == product_id)).first()
    if row is None:
        raise NotFoundError("Product")
    product = row[0]
    summary = _list_row(row)
    variants = [
        {"id": v.id, "sku": v.sku, "size": v.size, "color": v.color,
         "purchase_price": v.purchase_price, "selling_price": v.selling_price, "mrp": v.mrp,
         "current_stock": v.current_stock, "is_active": v.is_active}
        for v in product.variants
    ]
    return {
        "id": product.id, "name": product.name, "description": product.description,
        "category_id": product.category_id, "category_name": summary["category_name"],
        "brand_id": product.brand_id, "brand_name": summary["brand_name"],
        "unit": product.unit, "gst_percent": product.gst_percent, "min_stock": product.min_stock,
        "warranty_months": product.warranty_months,
        "is_active": product.is_active, "total_stock": summary["total_stock"],
        "stock_status": summary["stock_status"], "variants": variants, "created_at": product.created_at,
    }


def _check_references(db: Session, category_id, brand_id) -> None:
    category = db.get(Category, category_id)
    if category is None:
        raise AppError("Choose a valid category.", 400, {"category_id": "Choose a valid category."})
    if brand_id is not None and db.get(Brand, brand_id) is None:
        raise AppError("Choose a valid brand.", 400, {"brand_id": "Choose a valid brand."})


def _check_variant(v: VariantIn) -> None:
    if v.mrp and v.selling_price > v.mrp:
        raise AppError(f"Selling price is above the MRP for {v.sku}.", 400,
                       {"selling_price": "Selling price cannot be more than the MRP."})


def _check_sku_free(db: Session, sku: str, exclude_variant_id=None) -> None:
    stmt = select(ProductVariant.id).where(func.lower(ProductVariant.sku) == sku.lower())
    if exclude_variant_id is not None:
        stmt = stmt.where(ProductVariant.id != exclude_variant_id)
    if db.execute(stmt.limit(1)).first() is not None:
        raise AppError(f"SKU {sku} is already used by another variant.", 409, {"sku": "This SKU is already in use."})


def _add_variant(db: Session, product: Product, v: VariantIn, user_id) -> ProductVariant:
    _check_sku_free(db, v.sku)
    _check_variant(v)
    variant = ProductVariant(
        product_id=product.id, sku=v.sku, size=v.size, color=v.color,
        purchase_price=v.purchase_price, selling_price=v.selling_price, mrp=v.mrp,
        current_stock=0, is_active=v.is_active,
    )
    db.add(variant)
    db.flush()
    if v.opening_stock and dec(v.opening_stock) > 0:
        apply_stock_changes(db, [StockChange(variant.id, "opening_stock", dec(v.opening_stock),
                                             reason="Opening stock")], user_id)
    return variant


def create_product(db: Session, data: ProductIn, user_id) -> Product:
    _check_references(db, data.category_id, data.brand_id)
    product = Product(
        name=data.name, description=data.description, category_id=data.category_id,
        brand_id=data.brand_id, unit=data.unit, gst_percent=data.gst_percent,
        min_stock=data.min_stock, warranty_months=data.warranty_months, is_active=data.is_active,
    )
    db.add(product)
    db.flush()
    for v in data.variants:
        _add_variant(db, product, v, user_id)
    audit(db, user_id, "create", "product", product.id, {"name": product.name, "variants": len(data.variants)})
    db.commit()
    return product


def update_product(db: Session, product: Product, data: ProductUpdateIn, user_id) -> Product:
    if data.category_id is not None or data.brand_id is not None:
        _check_references(db, data.category_id or product.category_id,
                          data.brand_id if data.brand_id is not None else product.brand_id)
    for field in ("name", "description", "category_id", "brand_id", "unit", "gst_percent", "min_stock",
                  "warranty_months", "is_active"):
        value = getattr(data, field)
        if value is not None:
            setattr(product, field, value)
    if data.variants is not None:
        for v in data.variants:
            if v.id is None:
                _add_variant(db, product, v, user_id)
                continue
            variant = db.get(ProductVariant, v.id)
            if variant is None or variant.product_id != product.id:
                raise NotFoundError("Variant")
            _check_sku_free(db, v.sku, exclude_variant_id=variant.id)
            _check_variant(v)
            variant.sku, variant.size, variant.color = v.sku, v.size, v.color
            variant.purchase_price, variant.selling_price, variant.mrp = v.purchase_price, v.selling_price, v.mrp
            variant.is_active = v.is_active  # opening stock is not changed here; use stock adjustments
    db.flush()
    audit(db, user_id, "update", "product", product.id, data.model_dump(exclude_none=True, mode="json"))
    db.commit()
    return product


def has_movements(db: Session, variant_id) -> bool:
    return db.execute(select(StockMovement.id).where(StockMovement.variant_id == variant_id).limit(1)).first() is not None


def product_defaults(db: Session) -> dict:
    s = get_settings(db)
    return {"unit": s["default_unit"], "gst_percent": Decimal(s["default_gst_percent"]),
            "min_stock": Decimal(s["default_min_stock"])}


def get_product_or_404(db: Session, product_id: UUID) -> Product:
    return get_or_404(db, Product, product_id, "Product")
