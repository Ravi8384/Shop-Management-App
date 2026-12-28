from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require
from app.api.serializers import model_dict, page_out, plain
from app.core.errors import NotFoundError
from app.core.permissions import Permission
from app.db.session import get_db
from app.models.people import Employee
from app.schemas.operations import AttendanceBulkIn, EmployeeIn, SalaryPaymentIn
from app.services import people_service

router = APIRouter(tags=["staff"])


@router.get("/employees")
def list_employees(q: str | None = None, status: str | None = Query(None, pattern="^(active|inactive)$"),
                   sort: str | None = Query(None, pattern="^(name|salary|joined)$"),
                   order: str | None = Query(None, pattern="^(asc|desc)$"),
                   page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                   _: CurrentUser = Depends(require(Permission.MANAGE_STAFF)), db: Session = Depends(get_db)):
    rows, total = people_service.list_employees(db, q=q, status=status, sort=sort, order=order,
                                                page=page, page_size=page_size)
    return page_out(rows, total, page, page_size, model_dict)


@router.post("/employees", status_code=201)
def create_employee(body: EmployeeIn, current: CurrentUser = Depends(require(Permission.MANAGE_STAFF)),
                    db: Session = Depends(get_db)):
    return model_dict(people_service.save_employee(db, None, body, current.id))


@router.get("/employees/{employee_id}")
def get_employee(employee_id: UUID, _: CurrentUser = Depends(require(Permission.MANAGE_STAFF)),
                 db: Session = Depends(get_db)):
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise NotFoundError("Employee")
    return model_dict(employee)


@router.put("/employees/{employee_id}")
def update_employee(employee_id: UUID, body: EmployeeIn, current: CurrentUser = Depends(require(Permission.MANAGE_STAFF)),
                    db: Session = Depends(get_db)):
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise NotFoundError("Employee")
    return model_dict(people_service.save_employee(db, employee, body, current.id))


@router.get("/attendance")
def attendance_for_day(day: date = Query(..., alias="date"),
                       _: CurrentUser = Depends(require(Permission.MANAGE_STAFF)), db: Session = Depends(get_db)):
    return plain(people_service.attendance_for_day(db, day))


@router.post("/attendance", status_code=201)
def mark_attendance(body: AttendanceBulkIn, current: CurrentUser = Depends(require(Permission.MANAGE_STAFF)),
                    db: Session = Depends(get_db)):
    count = people_service.mark_attendance(db, body, current.id)
    return {"message": f"Attendance saved for {count} employees."}


@router.get("/attendance/summary")
def attendance_summary(month: str = Query(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
                       _: CurrentUser = Depends(require(Permission.MANAGE_STAFF)), db: Session = Depends(get_db)):
    return plain(people_service.attendance_month_summary(db, month))


@router.get("/salary/pending")
def pending_salary(month: str = Query(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
                   _: CurrentUser = Depends(require(Permission.MANAGE_STAFF)), db: Session = Depends(get_db)):
    return plain(people_service.pending_salaries(db, month))


@router.post("/salary/payments", status_code=201)
def pay_salary(body: SalaryPaymentIn, current: CurrentUser = Depends(require(Permission.MANAGE_STAFF)),
               db: Session = Depends(get_db)):
    return model_dict(people_service.record_salary(db, body, current.id))


@router.get("/salary/payments")
def salary_history(employee_id: UUID | None = None, page: int = Query(1, ge=1),
                   page_size: int = Query(25, ge=1, le=100),
                   _: CurrentUser = Depends(require(Permission.MANAGE_STAFF)), db: Session = Depends(get_db)):
    rows, total = people_service.salary_history(db, employee_id, page, page_size)
    return page_out(rows, total, page, page_size, lambda r: model_dict(r[0]))
