from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require
from app.api.serializers import page_out, plain
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.operations import AdjustmentIn
from app.services import inventory_service, report_service

router = APIRouter(prefix="/inventory", tags=["inventory"])


@router.get("")
def stock_levels(q: str | None = None, stock_status: str | None = Query(None, pattern="^(in_stock|low_stock|out_of_stock)$"),
                 category_id: UUID | None = None, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                 _: CurrentUser = Depends(require(Permission.VIEW_CATALOG)), db: Session = Depends(get_db)):
    rows = report_service.inventory_rows(db, stock_status, category_id, q)
    start = (page - 1) * page_size
    return {"items": plain(rows[start:start + page_size]), "total": len(rows), "page": page, "page_size": page_size}


@router.get("/low-stock")
def low_stock(_: CurrentUser = Depends(require(Permission.VIEW_CATALOG)), db: Session = Depends(get_db)):
    rows = report_service.inventory_rows(db, "low_stock") + report_service.inventory_rows(db, "out_of_stock")
    return plain(rows)


@router.get("/movements")
def movements(variant_id: UUID | None = None, movement_type: str | None = None,
              date_from: date | None = None, date_to: date | None = None,
              page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
              _: CurrentUser = Depends(require(Permission.VIEW_CATALOG)), db: Session = Depends(get_db)):
    rows, total = inventory_service.list_movements(db, variant_id, movement_type, date_from, date_to, page, page_size)

    def mapper(r):
        m, sku, name = r
        return {"id": m.id, "variant_id": m.variant_id, "sku": sku, "product_name": name,
                "movement_type": m.movement_type, "quantity": m.quantity, "balance_after": m.balance_after,
                "reference_type": m.reference_type, "reference_id": m.reference_id, "reason": m.reason,
                "movement_date": m.movement_date, "created_by_id": m.created_by_id}
    return page_out(rows, total, page, page_size, mapper)


@router.post("/adjustments", status_code=201)
def adjust(body: AdjustmentIn, current: CurrentUser = Depends(require(Permission.MANAGE_CATALOG)),
           db: Session = Depends(get_db)):
    inventory_service.create_adjustment(db, body, current.id)
    return {"message": "Stock has been updated."}
