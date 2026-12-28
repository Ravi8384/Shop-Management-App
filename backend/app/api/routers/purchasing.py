from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require
from app.api.serializers import model_dict, page_out, plain
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.operations import PurchaseIn, PurchaseReturnIn
from app.services import purchase_service

router = APIRouter(prefix="/purchases", tags=["purchases"])


def _detail(db: Session, purchase_id: UUID) -> dict:
    d = purchase_service.purchase_detail(db, purchase_id)
    return plain({
        **model_dict(d["purchase"], supplier_name=d["supplier"].name if d["supplier"] else ""),
        "lines": [model_dict(item, sku=sku, product_name=name) for item, sku, name in d["lines"]],
        "payments": [{**model_dict(p), "amount_applied": str(amt)} for p, amt in d["payments"]],
        "returns": [model_dict(r) for r in d["returns"]],
    })


@router.get("")
def list_purchases(q: str | None = None, supplier_id: UUID | None = None,
                   status: str | None = Query(None, pattern="^(draft|received|cancelled)$"),
                   payment: str | None = Query(None, pattern="^(unpaid|partial|paid)$"),
                   due: str | None = Query(None, pattern="^(open|overdue)$"),
                   date_from: date | None = None, date_to: date | None = None,
                   page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                   _: CurrentUser = Depends(require(Permission.MANAGE_PURCHASES)), db: Session = Depends(get_db)):
    rows, total = purchase_service.list_purchases(db, q=q, supplier_id=supplier_id, status=status, payment=payment,
                                                  due=due, date_from=date_from, date_to=date_to,
                                                  page=page, page_size=page_size)
    return page_out(rows, total, page, page_size, lambda r: {**model_dict(r[0]), "supplier_name": r[1]})


@router.post("", status_code=201)
def create_purchase(body: PurchaseIn, current: CurrentUser = Depends(require(Permission.MANAGE_PURCHASES)),
                    db: Session = Depends(get_db)):
    purchase = purchase_service.create_purchase(db, body, current.id)
    return _detail(db, purchase.id)


@router.get("/{purchase_id}")
def get_purchase(purchase_id: UUID, _: CurrentUser = Depends(require(Permission.MANAGE_PURCHASES)),
                 db: Session = Depends(get_db)):
    return _detail(db, purchase_id)


@router.post("/{purchase_id}/receive")
def receive(purchase_id: UUID, current: CurrentUser = Depends(require(Permission.MANAGE_PURCHASES)),
            db: Session = Depends(get_db)):
    purchase_service.receive_purchase(db, purchase_id, current.id)
    return _detail(db, purchase_id)


@router.post("/{purchase_id}/cancel")
def cancel(purchase_id: UUID, current: CurrentUser = Depends(require(Permission.MANAGE_PURCHASES)),
           db: Session = Depends(get_db)):
    purchase_service.cancel_draft_purchase(db, purchase_id, current.id)
    return _detail(db, purchase_id)


@router.post("/{purchase_id}/returns", status_code=201)
def purchase_return(purchase_id: UUID, body: PurchaseReturnIn,
                    current: CurrentUser = Depends(require(Permission.MANAGE_PURCHASES)), db: Session = Depends(get_db)):
    ret = purchase_service.purchase_return(db, purchase_id, body, current.id)
    return _detail(db, purchase_id) | {"return": model_dict(ret)}
