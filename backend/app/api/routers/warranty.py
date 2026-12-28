from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require
from app.api.serializers import model_dict, page_out, plain
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.operations import ClaimIn, ClaimUpdateIn, WarrantyIn
from app.services import warranty_service

router = APIRouter(prefix="/warranties", tags=["warranty"])


def _group_row(r) -> dict:
    """Maps one grouped row to the list output. 'id' is the group id, not a single warranty id."""
    return {
        "id": r.group_id,
        "variant_id": r.variant_id,
        "customer_id": r.customer_id,
        "sale_id": r.sale_id,
        "customer_name": r.customer_name or "Walk-in",
        "sku": r.sku,
        "product_name": r.product_name,
        "category_name": r.category_name,
        "purchase_date": r.purchase_date,
        "expiry_date": r.expiry_date,
        "duration_months": r.duration_months,
        "serial_number": r.serial_number,
        "quantity": r.quantity,
        "returned_quantity": r.returned_quantity,
        "warranty_number": r.first_number if r.first_number == r.last_number else f"{r.first_number} to {r.last_number}",
        "status": r.status,
    }


@router.get("")
def list_warranties(q: str | None = None,
                    status: str | None = Query(None, pattern="^(registered|under_review|approved|rejected|repaired|replaced|closed)$"),
                    expiring_by: date | None = None,
                    category_id: UUID | None = None,
                    customer_id: UUID | None = None,
                    validity: str | None = Query(None, pattern="^(active|expired)$"),
                    page: int = Query(1, ge=1),
                    page_size: int = Query(25, ge=1, le=100),
                    _: CurrentUser = Depends(require(Permission.VIEW_CATALOG)), db: Session = Depends(get_db)):
    rows, total = warranty_service.list_warranties(db, q=q, status=status, expiring_by=expiring_by,
                                                   category_id=category_id, customer_id=customer_id,
                                                   validity=validity, page=page, page_size=page_size)
    return page_out(rows, total, page, page_size, _group_row)


@router.post("", status_code=201)
def create_warranty(body: WarrantyIn, current: CurrentUser = Depends(require(Permission.MANAGE_WARRANTY)),
                    db: Session = Depends(get_db)):
    return model_dict(warranty_service.create_warranty(db, body, current.id))


@router.get("/{warranty_id}")
def get_warranty(warranty_id: UUID, _: CurrentUser = Depends(require(Permission.VIEW_CATALOG)),
                 db: Session = Depends(get_db)):
    d = warranty_service.warranty_detail(db, warranty_id)
    return plain({
        **model_dict(d["warranty"]),
        "sku": d["variant"].sku if d["variant"] else "",
        "product_name": d["product"].name if d["product"] else "",
        "customer_name": d["customer"].name if d["customer"] else "Walk-in",
        "claims": [model_dict(c) for c in d["claims"]],
    })


@router.post("/{warranty_id}/claims", status_code=201)
def add_claim(warranty_id: UUID, body: ClaimIn, current: CurrentUser = Depends(require(Permission.MANAGE_WARRANTY)),
              db: Session = Depends(get_db)):
    return model_dict(warranty_service.add_claim(db, warranty_id, body, current.id))


@router.put("/claims/{claim_id}")
def update_claim(claim_id: UUID, body: ClaimUpdateIn, current: CurrentUser = Depends(require(Permission.MANAGE_WARRANTY)),
                 db: Session = Depends(get_db)):
    return model_dict(warranty_service.update_claim(db, claim_id, body, current.id))
