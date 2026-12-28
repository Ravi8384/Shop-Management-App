"""Basic warranty tracking. The warranty status always follows its most recent claim."""
from datetime import date
from uuid import UUID

from sqlalchemy import case, distinct, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.db.sequences import WARRANTY_SEQ, next_number
from app.models.after_sales import Warranty, WarrantyClaim
from app.models.catalog import Category, Product, ProductVariant
from app.models.parties import Customer
from app.models.selling import Sale
from app.schemas.operations import ClaimIn, ClaimUpdateIn, WarrantyIn
from app.services.common import add_months, audit, get_or_404, get_settings, paginate


def create_warranty(db: Session, data: WarrantyIn, user_id: UUID | None) -> Warranty:
    get_or_404(db, ProductVariant, data.variant_id, "Product variant")
    if data.customer_id is not None:
        get_or_404(db, Customer, data.customer_id, "Customer")
    if data.sale_id is not None:
        get_or_404(db, Sale, data.sale_id, "Invoice")
    warranty = Warranty(
        warranty_number=next_number(db, WARRANTY_SEQ, "WR"),
        variant_id=data.variant_id, customer_id=data.customer_id, sale_id=data.sale_id,
        purchase_date=data.purchase_date, duration_months=data.duration_months,
        expiry_date=add_months(data.purchase_date, data.duration_months),
        serial_number=data.serial_number, status="registered",
    )
    db.add(warranty)
    db.flush()
    audit(db, user_id, "create", "warranty", warranty.id, {"number": warranty.warranty_number})
    db.commit()
    return warranty


def list_warranties(db: Session, *, q=None, status=None, expiring_by: date | None = None,
                    category_id: UUID | None = None, customer_id: UUID | None = None,
                    validity: str | None = None, page=1, page_size=25):
    """One row per group: the units of one invoice line (same customer, product, dates) form one group.

    Each unit is still stored as its own warranty, so serial numbers and claims stay per unit.
    Manual warranties (no invoice line) are their own group of one.
    """
    group_key = func.coalesce(Warranty.sale_item_id, Warranty.id)
    stmt = (select(
                group_key.label("group_id"),
                Warranty.variant_id.label("variant_id"),
                Warranty.customer_id.label("customer_id"),
                Warranty.sale_id.label("sale_id"),
                Warranty.purchase_date.label("purchase_date"),
                Warranty.duration_months.label("duration_months"),
                Warranty.expiry_date.label("expiry_date"),
                Warranty.serial_number.label("serial_number"),
                ProductVariant.sku.label("sku"),
                Customer.name.label("customer_name"),
                Product.name.label("product_name"),
                Category.name.label("category_name"),
                func.count(Warranty.id).label("quantity"),
                func.count(Warranty.id).filter(Warranty.status == "closed").label("returned_quantity"),
                func.min(Warranty.warranty_number).label("first_number"),
                func.max(Warranty.warranty_number).label("last_number"),
                case((func.count(distinct(Warranty.status)) == 1, func.min(Warranty.status)),
                     else_="mixed").label("status"),
            )
            .join(ProductVariant, ProductVariant.id == Warranty.variant_id)
            .join(Product, Product.id == ProductVariant.product_id)
            .join(Category, Category.id == Product.category_id)
            .outerjoin(Customer, Customer.id == Warranty.customer_id)
            .group_by(group_key, Warranty.variant_id, Warranty.customer_id, Warranty.sale_id,
                      Warranty.purchase_date, Warranty.duration_months, Warranty.expiry_date,
                      Warranty.serial_number, ProductVariant.sku, Customer.name, Product.name, Category.name)
            .order_by(Warranty.expiry_date, func.min(Warranty.warranty_number)))
    # Filters apply to individual units before they are grouped.
    unit_filters = []
    if q:
        like = f"%{q}%"
        stmt = stmt.where((Warranty.warranty_number.ilike(like)) | (Warranty.serial_number.ilike(like))
                          | (ProductVariant.sku.ilike(like)) | (Customer.name.ilike(like))
                          | (Product.name.ilike(like)))
    if status:
        unit_filters.append(Warranty.status == status)
    if expiring_by:
        unit_filters.append(Warranty.expiry_date <= expiring_by)
    if category_id:
        unit_filters.append(Product.category_id == category_id)
    if customer_id:
        unit_filters.append(Warranty.customer_id == customer_id)
    if validity == "active":
        unit_filters.append(Warranty.expiry_date >= date.today())
    elif validity == "expired":
        unit_filters.append(Warranty.expiry_date < date.today())
    if unit_filters:
        stmt = stmt.where(*unit_filters)
    return paginate(db, stmt, page, page_size)


def warranty_detail(db: Session, warranty_id: UUID) -> dict:
    warranty = get_or_404(db, Warranty, warranty_id, "Warranty")
    variant = db.get(ProductVariant, warranty.variant_id)
    product = db.get(Product, variant.product_id) if variant else None
    customer = db.get(Customer, warranty.customer_id) if warranty.customer_id else None
    claims = db.execute(
        select(WarrantyClaim).where(WarrantyClaim.warranty_id == warranty.id).order_by(WarrantyClaim.claim_date)
    ).scalars().all()
    return {"warranty": warranty, "variant": variant, "product": product, "customer": customer, "claims": claims}


def add_claim(db: Session, warranty_id: UUID, data: ClaimIn, user_id: UUID | None) -> WarrantyClaim:
    warranty = get_or_404(db, Warranty, warranty_id, "Warranty")
    if data.claim_date > warranty.expiry_date:
        raise AppError(f"This warranty expired on {warranty.expiry_date}. The claim cannot be registered.")
    open_claim = db.execute(
        select(WarrantyClaim.id).where(WarrantyClaim.warranty_id == warranty.id,
                                       WarrantyClaim.status == "under_review").limit(1)
    ).first()
    if open_claim is not None:
        raise AppError("A claim is already under review for this warranty. Update that claim first.")
    claim = WarrantyClaim(warranty_id=warranty.id, claim_date=data.claim_date,
                          issue_description=data.issue_description, status="under_review", created_by_id=user_id)
    db.add(claim)
    warranty.status = "under_review"
    db.flush()
    audit(db, user_id, "claim", "warranty", warranty.id, {"claim": str(claim.id)})
    db.commit()
    return claim


def update_claim(db: Session, claim_id: UUID, data: ClaimUpdateIn, user_id: UUID | None) -> WarrantyClaim:
    claim = get_or_404(db, WarrantyClaim, claim_id, "Warranty claim")
    warranty = get_or_404(db, Warranty, claim.warranty_id, "Warranty")
    if claim.status == "closed":
        raise AppError("A closed claim cannot be changed.")
    claim.status = data.status
    if data.resolution_notes:
        claim.resolution_notes = data.resolution_notes
    warranty.status = data.status
    audit(db, user_id, "claim_update", "warranty", warranty.id, {"status": data.status})
    db.commit()
    return claim
