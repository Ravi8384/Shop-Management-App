from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.sequences import EMPLOYEE_SEQ, next_number
from app.models.people import Attendance, Employee, SalaryPayment
from app.schemas.operations import AttendanceBulkIn, EmployeeIn, SalaryPaymentIn
from app.services.common import audit, dec, get_or_404, ordered, paginate


def list_employees(db: Session, *, q=None, status=None, sort=None, order=None, page=1, page_size=25):
    stmt = select(Employee)
    if q:
        like = f"%{q}%"
        stmt = stmt.where((Employee.name.ilike(like)) | (Employee.mobile.ilike(like))
                          | (Employee.employee_code.ilike(like)) | (Employee.designation.ilike(like)))
    if status:
        stmt = stmt.where(Employee.status == status)
    stmt = ordered(stmt, {"name": Employee.name, "salary": Employee.monthly_salary,
                          "joined": Employee.joining_date}, sort, order, Employee.name)
    rows, total = paginate(db, stmt, page, page_size)
    return [r[0] for r in rows], total


def save_employee(db: Session, employee: Employee | None, data: EmployeeIn, user_id: UUID | None) -> Employee:
    if employee is None:
        employee = Employee(employee_code=next_number(db, EMPLOYEE_SEQ, "EMP"))
        db.add(employee)
    for field in ("name", "mobile", "email", "address", "designation", "joining_date", "monthly_salary", "status"):
        setattr(employee, field, getattr(data, field))
    db.flush()
    audit(db, user_id, "save", "employee", employee.id, {"code": employee.employee_code})
    db.commit()
    return employee


def mark_attendance(db: Session, data: AttendanceBulkIn, user_id: UUID | None) -> int:
    """Marks many employees for one day. Re-marking a day updates the existing row."""
    ids = [r.employee_id for r in data.records]
    if len(set(ids)) != len(ids):
        raise AppError("Each employee can be marked once per day.")
    employees = {e.id: e for e in db.execute(select(Employee).where(Employee.id.in_(ids))).scalars()}
    if len(employees) != len(ids):
        raise AppError("One of the employees does not exist.")
    existing = {
        a.employee_id: a for a in db.execute(
            select(Attendance).where(Attendance.employee_id.in_(ids), Attendance.attendance_date == data.attendance_date)
        ).scalars()
    }
    for record in data.records:
        row = existing.get(record.employee_id)
        if row is None:
            db.add(Attendance(employee_id=record.employee_id, attendance_date=data.attendance_date,
                              status=record.status, marked_by_id=user_id))
        else:
            row.status = record.status
            row.marked_by_id = user_id
    audit(db, user_id, "attendance", "attendance", data.attendance_date.isoformat(), {"count": len(ids)})
    db.commit()
    return len(ids)


def attendance_for_day(db: Session, day: date):
    """Every active employee with their status for the day (blank when not yet marked)."""
    rows = db.execute(
        select(Employee, Attendance.status)
        .outerjoin(Attendance, (Attendance.employee_id == Employee.id) & (Attendance.attendance_date == day))
        .where(Employee.status == "active").order_by(Employee.name)
    ).all()
    return [{"employee_id": e.id, "employee_name": e.name, "employee_code": e.employee_code,
             "status": status} for e, status in rows]


def attendance_month_summary(db: Session, month: str):
    """Counts per employee for YYYY-MM."""
    year, mon = (int(x) for x in month.split("-"))
    start = date(year, mon, 1)
    end = date(year + (mon // 12), mon % 12 + 1, 1)
    rows = db.execute(
        select(Employee.id, Employee.name, Employee.employee_code, Attendance.status, func.count(Attendance.id))
        .join(Attendance, (Attendance.employee_id == Employee.id)
              & (Attendance.attendance_date >= start) & (Attendance.attendance_date < end))
        .group_by(Employee.id, Employee.name, Employee.employee_code, Attendance.status)
        .order_by(Employee.name)
    ).all()
    summary: dict = {}
    for emp_id, name, code, status, count in rows:
        item = summary.setdefault(emp_id, {"employee_id": emp_id, "employee_name": name, "employee_code": code,
                                           "present": 0, "absent": 0, "half_day": 0})
        item[status] = count
    return list(summary.values())


def record_salary(db: Session, data: SalaryPaymentIn, user_id: UUID | None) -> SalaryPayment:
    employee = get_or_404(db, Employee, data.employee_id, "Employee")
    paid = dec(db.execute(
        select(func.coalesce(func.sum(SalaryPayment.amount), 0))
        .where(SalaryPayment.employee_id == employee.id, SalaryPayment.salary_month == data.salary_month)
    ).scalar_one())
    pending = dec(employee.monthly_salary) - paid
    if dec(data.amount) > pending:
        raise AppError(f"Only {pending} is pending for {data.salary_month}.", 400, {"amount": "More than pending salary."})
    row = SalaryPayment(employee_id=employee.id, salary_month=data.salary_month, amount=data.amount,
                        payment_date=data.payment_date, payment_method=data.payment_method,
                        notes=data.notes, created_by_id=user_id)
    db.add(row)
    db.flush()
    audit(db, user_id, "salary", "employee", employee.id, {"month": data.salary_month, "amount": str(data.amount)})
    db.commit()
    return row


def pending_salaries(db: Session, month: str):
    employees = db.execute(select(Employee).where(Employee.status == "active").order_by(Employee.name)).scalars().all()
    paid_map = dict(db.execute(
        select(SalaryPayment.employee_id, func.sum(SalaryPayment.amount))
        .where(SalaryPayment.salary_month == month).group_by(SalaryPayment.employee_id)
    ).all())
    rows = []
    for e in employees:
        paid = dec(paid_map.get(e.id, 0))
        rows.append({"employee_id": e.id, "employee_name": e.name, "employee_code": e.employee_code,
                     "monthly_salary": e.monthly_salary, "paid": paid,
                     "pending": max(dec(e.monthly_salary) - paid, Decimal("0"))})
    return rows


def salary_history(db: Session, employee_id: UUID | None = None, page=1, page_size=25):
    stmt = select(SalaryPayment).order_by(SalaryPayment.payment_date.desc())
    if employee_id:
        stmt = stmt.where(SalaryPayment.employee_id == employee_id)
    return paginate(db, stmt, page, page_size)
