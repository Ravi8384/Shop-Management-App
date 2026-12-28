"""Reports and dashboard. All figures come from the database. Gross profit and estimated net profit
are always returned as separate numbers so they cannot be confused."""
import csv
import io
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from app.models.catalog import Category, Product, ProductVariant
from app.models.finance import Expense
from app.models.parties import Customer, Supplier
from app.models.people import SalaryPayment
from app.models.purchasing import Purchase
from app.models.selling import Sale, SaleItem
from app.services.common import dec, end_of_day, start_of_day, utcnow
from app.services.inventory_service import stock_status
from app.services.parties_service import customer_outstanding_map, supplier_outstanding_map
from app.utils.money import proportional, r2

ZERO = Decimal("0")


def _sale_items_between(db: Session, date_from: date, date_to: date):
    return db.execute(
        select(SaleItem, Sale, ProductVariant.sku, Product.name, Customer.name)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .join(ProductVariant, ProductVariant.id == SaleItem.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .outerjoin(Customer, Customer.id == Sale.customer_id)
        .where(Sale.status == "confirmed",
               Sale.sale_date >= start_of_day(date_from), Sale.sale_date <= end_of_day(date_to))
    ).all()


def _net(item: SaleItem) -> tuple[Decimal, Decimal, Decimal]:
    """(net quantity, net taxable revenue, net cost) after returns recorded so far."""
    qty = dec(item.quantity)
    net_qty = qty - dec(item.returned_quantity)
    net_taxable = proportional(net_qty, qty, dec(item.taxable_amount))
    net_cost = r2(dec(item.unit_cost) * net_qty)
    return net_qty, net_taxable, net_cost


def gross_profit(db: Session, date_from: date, date_to: date) -> dict:
    revenue = cost = ZERO
    for item, *_ in _sale_items_between(db, date_from, date_to):
        _, rev, c = _net(item)
        revenue += rev
        cost += c
    return {"revenue_excl_gst": r2(revenue), "cost_of_goods": r2(cost), "gross_profit": r2(revenue - cost)}


def profit_and_loss(db: Session, date_from: date, date_to: date) -> dict:
    gp = gross_profit(db, date_from, date_to)
    expenses = dec(db.execute(
        select(func.coalesce(func.sum(Expense.amount), 0))
        .where(Expense.expense_date >= date_from, Expense.expense_date <= date_to)).scalar_one())
    salaries = dec(db.execute(
        select(func.coalesce(func.sum(SalaryPayment.amount), 0))
        .where(SalaryPayment.payment_date >= date_from, SalaryPayment.payment_date <= date_to)).scalar_one())
    return {
        **gp,
        "operating_expenses": r2(expenses),
        "salary_payments": r2(salaries),
        "estimated_net_profit": r2(gp["gross_profit"] - expenses - salaries),
        "note": "Gross profit is revenue less cost of goods sold. Estimated net profit also deducts "
                "expenses and salary payments. It is not an audited figure and ignores tax and depreciation.",
    }


def sales_report(db: Session, date_from: date, date_to: date, group: str = "day") -> list[dict]:
    trunc = "month" if group == "month" else "day"
    period = func.date_trunc(literal_column(f"'{trunc}'"), Sale.sale_date).label("period")
    rows = db.execute(
        select(period, func.count(Sale.id), func.sum(Sale.taxable_total), func.sum(Sale.gst_total),
               func.sum(Sale.grand_total), func.sum(Sale.paid_amount))
        .where(Sale.status == "confirmed",
               Sale.sale_date >= start_of_day(date_from), Sale.sale_date <= end_of_day(date_to))
        .group_by(period).order_by(period)
    ).all()
    return [{"period": p.date().isoformat(), "invoices": n, "taxable": dec(t), "gst": dec(g),
             "total": dec(tot), "paid": dec(pd)} for p, n, t, g, tot, pd in rows]


def sales_by_product(db: Session, date_from: date, date_to: date) -> list[dict]:
    agg: dict = {}
    for item, sale, sku, name, _ in _sale_items_between(db, date_from, date_to):
        net_qty, net_taxable, net_cost = _net(item)
        row = agg.setdefault(item.variant_id, {"sku": sku, "product": name, "quantity": ZERO,
                                               "revenue_excl_gst": ZERO, "cost": ZERO})
        row["quantity"] += net_qty
        row["revenue_excl_gst"] += net_taxable
        row["cost"] += net_cost
    out = []
    for r in sorted(agg.values(), key=lambda x: x["revenue_excl_gst"], reverse=True):
        out.append({**r, "gross_profit": r2(r["revenue_excl_gst"] - r["cost"])})
    return out


def sales_by_customer(db: Session, date_from: date, date_to: date) -> list[dict]:
    agg: dict = {}
    for item, sale, _sku, _name, customer_name in _sale_items_between(db, date_from, date_to):
        key = sale.customer_id or "walk-in"
        row = agg.setdefault(key, {"customer": customer_name or "Walk-in customer", "invoices": set(),
                                   "revenue_excl_gst": ZERO, "gross_profit_base": ZERO})
        _, net_taxable, net_cost = _net(item)
        row["invoices"].add(sale.id)
        row["revenue_excl_gst"] += net_taxable
        row["gross_profit_base"] += net_taxable - net_cost
    return sorted(
        [{"customer": r["customer"], "invoices": len(r["invoices"]), "revenue_excl_gst": r2(r["revenue_excl_gst"]),
          "gross_profit": r2(r["gross_profit_base"])} for r in agg.values()],
        key=lambda x: x["revenue_excl_gst"], reverse=True)


def purchases_monthly(db: Session, date_from: date, date_to: date) -> list[dict]:
    period = func.date_trunc(literal_column("'month'"), Purchase.purchase_date).label("period")
    rows = db.execute(
        select(period, func.count(Purchase.id), func.sum(Purchase.total_amount), func.sum(Purchase.paid_amount))
        .where(Purchase.status == "received", Purchase.purchase_date >= date_from, Purchase.purchase_date <= date_to)
        .group_by(period).order_by(period)
    ).all()
    return [{"period": p.date().isoformat(), "purchases": n, "total": dec(t), "paid": dec(pd)}
            for p, n, t, pd in rows]


def purchases_by_supplier(db: Session, date_from: date, date_to: date) -> list[dict]:
    rows = db.execute(
        select(Supplier.name, func.count(Purchase.id), func.sum(Purchase.total_amount))
        .join(Supplier, Supplier.id == Purchase.supplier_id)
        .where(Purchase.status == "received", Purchase.purchase_date >= date_from, Purchase.purchase_date <= date_to)
        .group_by(Supplier.name).order_by(func.sum(Purchase.total_amount).desc())
    ).all()
    return [{"supplier": n, "purchases": c, "total": dec(t)} for n, c, t in rows]


def inventory_rows(db: Session, stock_state: str | None = None, category_id=None, q: str | None = None) -> list[dict]:
    stmt = (select(ProductVariant, Product, Category.name)
            .join(Product, Product.id == ProductVariant.product_id)
            .join(Category, Category.id == Product.category_id)
            .where(ProductVariant.is_active.is_(True), Product.is_active.is_(True))
            .order_by(Product.name, ProductVariant.sku))
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    if q:
        stmt = stmt.where((Product.name.ilike(f"%{q}%")) | (ProductVariant.sku.ilike(f"%{q}%")))
    out = []
    for variant, product, category in db.execute(stmt).all():
        status = stock_status(variant.current_stock, product.min_stock)
        if stock_state and status != stock_state:
            continue
        stock = dec(variant.current_stock)
        out.append({
            "sku": variant.sku, "product": product.name, "category": category,
            "size": variant.size, "color": variant.color, "unit": product.unit,
            "current_stock": stock, "min_stock": dec(product.min_stock),
            "purchase_price": dec(variant.purchase_price), "selling_price": dec(variant.selling_price),
            "stock_value": r2(stock * dec(variant.purchase_price)), "status": status,
        })
    return out


def inventory_valuation(db: Session) -> dict:
    rows = inventory_rows(db)
    by_category: dict = {}
    for r in rows:
        by_category[r["category"]] = by_category.get(r["category"], ZERO) + r["stock_value"]
    return {"total_value": r2(sum((r["stock_value"] for r in rows), ZERO)),
            "by_category": [{"category": k, "value": r2(v)} for k, v in sorted(by_category.items())]}


def customer_outstanding_report(db: Session) -> list[dict]:
    customers = db.execute(select(Customer).where(Customer.is_active.is_(True)).order_by(Customer.name)).scalars().all()
    balances = customer_outstanding_map(db, [c.id for c in customers])
    return [{"name": c.name, "type": c.customer_type, "mobile": c.mobile, "credit_limit": dec(c.credit_limit),
             "outstanding": balances.get(c.id, ZERO)} for c in customers if balances.get(c.id, ZERO) != 0]


def supplier_outstanding_report(db: Session) -> list[dict]:
    suppliers = db.execute(select(Supplier).where(Supplier.is_active.is_(True)).order_by(Supplier.name)).scalars().all()
    balances = supplier_outstanding_map(db, [s.id for s in suppliers])
    return [{"name": s.name, "phone": s.phone, "payment_terms": s.payment_terms,
             "outstanding": balances.get(s.id, ZERO)} for s in suppliers if balances.get(s.id, ZERO) != 0]


def monthly_expenses(db: Session, date_from: date, date_to: date) -> list[dict]:
    period = func.date_trunc(literal_column("'month'"), Expense.expense_date).label("period")
    rows = db.execute(
        select(period, func.sum(Expense.amount))
        .where(Expense.expense_date >= date_from, Expense.expense_date <= date_to)
        .group_by(period).order_by(period)
    ).all()
    return [{"period": p.date().isoformat(), "total": dec(t)} for p, t in rows]


def to_csv(headers: list[str], rows: list[list]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(["" if v is None else (str(v) if isinstance(v, (Decimal, date, datetime)) else v) for v in row])
    return buffer.getvalue()


# ---- dashboard -------------------------------------------------------------

def dashboard(db: Session) -> dict:
    today = utcnow().date()
    month_start = today.replace(day=1)
    days_back = today - timedelta(days=29)
    year_back = (month_start - timedelta(days=330)).replace(day=1)

    def sales_sum(d_from: date, d_to: date) -> Decimal:
        return dec(db.execute(
            select(func.coalesce(func.sum(Sale.grand_total), 0))
            .where(Sale.status == "confirmed",
                   Sale.sale_date >= start_of_day(d_from), Sale.sale_date <= end_of_day(d_to))
        ).scalar_one())

    def count(stmt):
        return db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()

    gp_month = gross_profit(db, month_start, today)
    expenses_month = dec(db.execute(
        select(func.coalesce(func.sum(Expense.amount), 0))
        .where(Expense.expense_date >= month_start, Expense.expense_date <= today)).scalar_one())
    customer_due = sum(customer_outstanding_map(db).values(), ZERO)
    supplier_due = sum(supplier_outstanding_map(db).values(), ZERO)
    low = [r for r in inventory_rows(db, "low_stock")] + [r for r in inventory_rows(db, "out_of_stock")]

    daily = db.execute(
        select(func.date_trunc(literal_column("'day'"), Sale.sale_date), func.sum(Sale.grand_total))
        .where(Sale.status == "confirmed", Sale.sale_date >= start_of_day(days_back))
        .group_by(func.date_trunc(literal_column("'day'"), Sale.sale_date)).order_by(func.date_trunc(literal_column("'day'"), Sale.sale_date))
    ).all()
    monthly = db.execute(
        select(func.date_trunc(literal_column("'month'"), Sale.sale_date), func.sum(Sale.grand_total))
        .where(Sale.status == "confirmed", Sale.sale_date >= start_of_day(year_back))
        .group_by(func.date_trunc(literal_column("'month'"), Sale.sale_date)).order_by(func.date_trunc(literal_column("'month'"), Sale.sale_date))
    ).all()
    top = db.execute(
        select(Product.name, func.sum(SaleItem.quantity - SaleItem.returned_quantity).label("qty"))
        .join(ProductVariant, ProductVariant.id == SaleItem.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .where(Sale.status == "confirmed", Sale.sale_date >= start_of_day(days_back))
        .group_by(Product.name).order_by(func.sum(SaleItem.quantity - SaleItem.returned_quantity).desc()).limit(8)
    ).all()

    recent_sales = db.execute(
        select(Sale, Customer.name).outerjoin(Customer, Customer.id == Sale.customer_id)
        .order_by(Sale.sale_date.desc()).limit(8)).all()
    recent_purchases = db.execute(
        select(Purchase, Supplier.name).join(Supplier, Supplier.id == Purchase.supplier_id)
        .where(Purchase.status == "received").order_by(Purchase.purchase_date.desc(), Purchase.created_at.desc())
        .limit(8)).all()
    pending = db.execute(
        select(Sale, Customer.name).join(Customer, Customer.id == Sale.customer_id)
        .where(Sale.status == "confirmed", Sale.outstanding_amount > 0)
        .order_by(Sale.sale_date).limit(8)).all()

    return {
        "today_sales": sales_sum(today, today),
        "monthly_sales": sales_sum(month_start, today),
        "total_products": count(select(Product.id).where(Product.is_active.is_(True))),
        "total_customers": count(select(Customer.id).where(Customer.is_active.is_(True))),
        "total_suppliers": count(select(Supplier.id).where(Supplier.is_active.is_(True))),
        "low_stock_products": len({r["sku"] for r in low}),
        "customer_outstanding": r2(customer_due),
        "supplier_outstanding": r2(supplier_due),
        "monthly_expenses": r2(expenses_month),
        "estimated_gross_profit_month": gp_month["gross_profit"],
        "daily_sales": [{"date": d.date().isoformat(), "total": dec(t)} for d, t in daily],
        "monthly_sales_trend": [{"month": m.strftime("%Y-%m"), "total": dec(t)} for m, t in monthly],
        "top_products": [{"product": n, "quantity": dec(q)} for n, q in top],
        "low_stock": low[:10],
        "recent_sales": [{"id": s.id, "invoice_number": s.invoice_number, "sale_date": s.sale_date,
                          "customer_name": n or "Walk-in", "grand_total": s.grand_total,
                          "outstanding": s.outstanding_amount} for s, n in recent_sales],
        "recent_purchases": [{"id": p.id, "purchase_number": p.purchase_number, "purchase_date": p.purchase_date,
                              "supplier_name": n, "total": p.total_amount} for p, n in recent_purchases],
        "pending_customer_payments": [{"id": s.id, "invoice_number": s.invoice_number, "customer_name": n,
                                       "outstanding": s.outstanding_amount, "sale_date": s.sale_date}
                                      for s, n in pending],
    }
