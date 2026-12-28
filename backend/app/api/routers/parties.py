from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require
from app.api.serializers import model_dict, page_out, plain
from app.core.permissions import Permission
from app.db.session import get_db
from app.models.parties import Customer, Supplier
from app.schemas.operations import CustomerIn, SupplierIn, SupplierWarrantyReceiveIn, SupplierWarrantySendIn
from app.services import parties_service, purchase_service, supplier_warranty_service
from app.services.common import get_or_404

router = APIRouter(tags=["parties"])


@router.get("/customers")
def list_customers(q: str | None = None, customer_type: str | None = None, owing: bool | None = None,
                   active: bool | None = None, sort: str | None = Query(None, pattern="^(name|type|limit)$"),
                   order: str | None = Query(None, pattern="^(asc|desc)$"),
                   page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                   _: CurrentUser = Depends(require(Permission.VIEW_CATALOG)), db: Session = Depends(get_db)):
    items, total = parties_service.list_customers(db, q=q, customer_type=customer_type, owing=owing, active=active,
                                                  sort=sort, order=order, page=page, page_size=page_size)
    return {"items": plain(items), "total": total, "page": page, "page_size": page_size}


@router.post("/customers", status_code=201)
def create_customer(body: CustomerIn, current: CurrentUser = Depends(require(Permission.MANAGE_PARTIES)),
                    db: Session = Depends(get_db)):
    customer = parties_service.save_customer(db, None, body, current.id)
    return parties_service.customer_detail(db, customer.id)


@router.get("/customers/{customer_id}/statement")
def customer_statement(customer_id: UUID, _: CurrentUser = Depends(require(Permission.VIEW_CATALOG)),
                       db: Session = Depends(get_db)):
    return plain(parties_service.customer_statement(db, customer_id))


@router.get("/customers/{customer_id}")
def customer_detail(customer_id: UUID, _: CurrentUser = Depends(require(Permission.VIEW_CATALOG)),
                    db: Session = Depends(get_db)):
    d = parties_service.customer_detail(db, customer_id)
    d["recent_sales"] = [model_dict(s) for s in d["recent_sales"]]
    d["payments"] = [model_dict(p) for p in d["payments"]]
    return plain(d)


@router.put("/customers/{customer_id}")
def update_customer(customer_id: UUID, body: CustomerIn, current: CurrentUser = Depends(require(Permission.MANAGE_PARTIES)),
                    db: Session = Depends(get_db)):
    customer = get_or_404(db, Customer, customer_id, "Customer")
    parties_service.save_customer(db, customer, body, current.id)
    return parties_service.customer_detail(db, customer.id)


@router.get("/suppliers")
def list_suppliers(q: str | None = None, owing: bool | None = None, active: bool | None = None,
                   sort: str | None = Query(None, pattern="^(name)$"), order: str | None = Query(None, pattern="^(asc|desc)$"),
                   page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                   _: CurrentUser = Depends(require(Permission.MANAGE_PURCHASES)), db: Session = Depends(get_db)):
    items, total = parties_service.list_suppliers(db, q=q, owing=owing, active=active, sort=sort, order=order,
                                                  page=page, page_size=page_size)
    return {"items": plain(items), "total": total, "page": page, "page_size": page_size}


@router.post("/suppliers", status_code=201)
def create_supplier(body: SupplierIn, current: CurrentUser = Depends(require(Permission.MANAGE_PARTIES)),
                    db: Session = Depends(get_db)):
    supplier = parties_service.save_supplier(db, None, body, current.id)
    return parties_service.supplier_detail(db, supplier.id)


@router.get("/suppliers/{supplier_id}/statement")
def supplier_statement(supplier_id: UUID, _: CurrentUser = Depends(require(Permission.MANAGE_PURCHASES)),
                       db: Session = Depends(get_db)):
    return plain(parties_service.supplier_statement(db, supplier_id))


@router.get("/suppliers/{supplier_id}/bills")
def supplier_bills(supplier_id: UUID, page: int = Query(1, ge=1), page_size: int = Query(100, ge=1, le=200),
                   _: CurrentUser = Depends(require(Permission.MANAGE_PURCHASES)), db: Session = Depends(get_db)):
    return plain(purchase_service.supplier_bills(db, supplier_id, page=page, page_size=page_size))


@router.get("/suppliers/{supplier_id}")
def supplier_detail(supplier_id: UUID, _: CurrentUser = Depends(require(Permission.MANAGE_PURCHASES)),
                    db: Session = Depends(get_db)):
    d = parties_service.supplier_detail(db, supplier_id)
    d["purchases"] = [model_dict(p) for p in d["purchases"]]
    d["payments"] = [model_dict(p) for p in d["payments"]]
    return plain(d)


@router.put("/suppliers/{supplier_id}")
def update_supplier(supplier_id: UUID, body: SupplierIn, current: CurrentUser = Depends(require(Permission.MANAGE_PARTIES)),
                    db: Session = Depends(get_db)):
    supplier = get_or_404(db, Supplier, supplier_id, "Supplier")
    parties_service.save_supplier(db, supplier, body, current.id)
    return parties_service.supplier_detail(db, supplier.id)


@router.get("/suppliers/{supplier_id}/warranty-returns")
def supplier_warranty_returns(supplier_id: UUID, _: CurrentUser = Depends(require(Permission.MANAGE_PURCHASES)),
                              db: Session = Depends(get_db)):
    return plain({"items": supplier_warranty_service.list_returns(db, supplier_id)})


@router.post("/suppliers/{supplier_id}/warranty-returns", status_code=201)
def send_warranty_items(supplier_id: UUID, body: SupplierWarrantySendIn,
                        current: CurrentUser = Depends(require(Permission.MANAGE_PURCHASES)), db: Session = Depends(get_db)):
    ret = supplier_warranty_service.send_to_supplier(db, supplier_id, body, current.id)
    return {"id": str(ret.id), "return_number": ret.return_number}


@router.post("/suppliers/{supplier_id}/warranty-returns/{return_id}/receive")
def receive_warranty_items(supplier_id: UUID, return_id: UUID, body: SupplierWarrantyReceiveIn,
                           current: CurrentUser = Depends(require(Permission.MANAGE_PURCHASES)), db: Session = Depends(get_db)):
    supplier_warranty_service.receive_from_supplier(db, supplier_id, return_id, body, current.id)
    return plain({"items": supplier_warranty_service.list_returns(db, supplier_id)})

