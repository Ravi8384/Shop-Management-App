from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require
from app.api.serializers import model_dict, page_out
from app.core.permissions import Permission
from app.db.session import get_db
from app.models.catalog import Brand, Category
from app.schemas.catalog import BrandIn, CategoryIn, ProductIn, ProductUpdateIn
from app.services import catalog_service
from app.services.common import get_or_404

router = APIRouter(tags=["catalog"])


# ---- categories ----------------------------------------------------------------

@router.get("/categories")
def list_categories(q: str | None = None, active: bool | None = None,
                    _: CurrentUser = Depends(require(Permission.VIEW_CATALOG)), db: Session = Depends(get_db)):
    rows = catalog_service.list_categories(db, q, active)
    return [model_dict(c, product_count=n) for c, n in rows]


@router.post("/categories", status_code=201)
def create_category(body: CategoryIn, current: CurrentUser = Depends(require(Permission.MANAGE_CATALOG)),
                    db: Session = Depends(get_db)):
    return model_dict(catalog_service.save_category(db, None, body, current.id))


@router.put("/categories/{category_id}")
def update_category(category_id: UUID, body: CategoryIn,
                    current: CurrentUser = Depends(require(Permission.MANAGE_CATALOG)), db: Session = Depends(get_db)):
    category = get_or_404(db, Category, category_id, "Category")
    return model_dict(catalog_service.save_category(db, category, body, current.id))


@router.get("/brands")
def list_brands(q: str | None = None, _: CurrentUser = Depends(require(Permission.VIEW_CATALOG)),
                db: Session = Depends(get_db)):
    return [model_dict(b) for b in catalog_service.list_brands(db, q)]


@router.post("/brands", status_code=201)
def create_brand(body: BrandIn, current: CurrentUser = Depends(require(Permission.MANAGE_CATALOG)),
                 db: Session = Depends(get_db)):
    return model_dict(catalog_service.save_brand(db, None, body, current.id))


@router.put("/brands/{brand_id}")
def update_brand(brand_id: UUID, body: BrandIn, current: CurrentUser = Depends(require(Permission.MANAGE_CATALOG)),
                 db: Session = Depends(get_db)):
    brand = get_or_404(db, Brand, brand_id, "Brand")
    return model_dict(catalog_service.save_brand(db, brand, body, current.id))


# ---- products ------------------------------------------------------------------

@router.get("/products")
def list_products(q: str | None = None, category_id: UUID | None = None, brand_id: UUID | None = None,
                  stock_status: str | None = Query(None, pattern="^(in_stock|low_stock|out_of_stock)$"),
                  active: bool | None = None, sort: str | None = Query(None, pattern="^(name|price|stock)$"),
                  order: str | None = Query(None, pattern="^(asc|desc)$"),
                  page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                  _: CurrentUser = Depends(require(Permission.VIEW_CATALOG)), db: Session = Depends(get_db)):
    items, total = catalog_service.list_products(
        db, q=q, category_id=category_id, brand_id=brand_id,
        stock_state=stock_status, active=active, sort=sort, order=order, page=page, page_size=page_size)
    return page_out(items, total, page, page_size)


@router.post("/products", status_code=201)
def create_product(body: ProductIn, current: CurrentUser = Depends(require(Permission.MANAGE_CATALOG)),
                   db: Session = Depends(get_db)):
    product = catalog_service.create_product(db, body, current.id)
    return catalog_service.get_product(db, product.id)


@router.get("/products/{product_id}")
def get_product(product_id: UUID, _: CurrentUser = Depends(require(Permission.VIEW_CATALOG)),
                db: Session = Depends(get_db)):
    return catalog_service.get_product(db, product_id)


@router.put("/products/{product_id}")
def update_product(product_id: UUID, body: ProductUpdateIn,
                   current: CurrentUser = Depends(require(Permission.MANAGE_CATALOG)), db: Session = Depends(get_db)):
    product = catalog_service.get_product_or_404(db, product_id)
    catalog_service.update_product(db, product, body, current.id)
    return catalog_service.get_product(db, product.id)


@router.delete("/products/{product_id}")
def deactivate_product(product_id: UUID, current: CurrentUser = Depends(require(Permission.MANAGE_CATALOG)),
                       db: Session = Depends(get_db)):
    """Products are never deleted (sales and stock history depend on them). This deactivates the product."""
    from app.services.common import audit
    product = catalog_service.get_product_or_404(db, product_id)
    product.is_active = False
    audit(db, current.id, "deactivate", "product", product.id, {"name": product.name})
    db.commit()
    return catalog_service.get_product(db, product.id)

