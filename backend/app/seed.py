"""Seeds master data so a fresh database is usable immediately.

Idempotent: running it twice does not duplicate anything.

    python -m app.seed
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import get_session_factory
from app.models.auth import Role, ShopSetting, User
from app.models.catalog import Brand, Category, Product, ProductVariant
from app.models.finance import ExpenseCategory
from app.models.parties import Customer, Supplier
from app.models.people import Employee
from app.services.common import SETTING_DEFAULTS, utcnow
from app.services.inventory_service import StockChange, apply_stock_changes

ROLES = ["admin", "manager", "cashier"]
EXPENSE_CATEGORIES = ["Rent", "Electricity", "Salary", "Transportation",
                      "Maintenance", "Internet", "Miscellaneous"]
CATEGORIES = ["Wires & Cables", "Switches & Sockets", "Lighting", "MCB & Protection", "Tools"]
BRANDS = ["Havells", "Polycab", "Anchor", "Philips", "Generic"]

# name, category, brand, unit, gst, min_stock, [(sku, size, color, purchase, selling, mrp, opening_stock)]
PRODUCTS = [
    ("House Wire 1.5 sq mm", "Wires & Cables", "Havells", "meter", "18", "50",
     [("WIRE-15-RED", "1.5 sq mm", "Red", "28", "34", "38", "300"),
      ("WIRE-15-BLK", "1.5 sq mm", "Black", "28", "34", "38", "250")]),
    ("Modular Switch 6A", "Switches & Sockets", "Anchor", "piece", "18", "10",
     [("SW-6A-WHT", "6A", "White", "40", "52", "60", "40")]),
    ("LED Bulb 9W", "Lighting", "Philips", "piece", "12", "15",
     [("LED-9W-6500K", "9W", "Cool White", "65", "85", "99", "60"),
      ("LED-9W-3000K", "9W", "Warm White", "65", "85", "99", "8")]),
    ("MCB Single Pole 32A", "MCB & Protection", "Havells", "piece", "18", "5",
     [("MCB-1P-32", "32A", "", "120", "155", "175", "20")]),
]

SUPPLIERS = [("Sri Ganesh Electricals", "Ganesh Kumar", "9000000001")]
CUSTOMERS = [("Ravi Contractors", "wholesale", "9000000002", "50000"),
             ("Meena Home Owner", "retail", "9000000003", "0")]
EMPLOYEES = [("EMP-000001", "Suresh Babu", "Helper", "12000"),
             ("EMP-000002", "Arun Kumar", "Electrician", "18000")]


def _get_or_create(db, model, lookup: dict, values: dict | None = None):
    obj = db.execute(select(model).filter_by(**lookup)).scalar_one_or_none()
    if obj is None:
        obj = model(**lookup, **(values or {}))
        db.add(obj)
        db.flush()
    return obj


def seed(db) -> dict[str, int]:
    settings = get_settings()
    created = {"roles": 0, "admin": 0, "categories": 0, "products": 0}

    roles = {}
    for name in ROLES:
        role = db.execute(select(Role).filter_by(name=name)).scalar_one_or_none()
        if role is None:
            role = Role(name=name)
            db.add(role)
            created["roles"] += 1
        roles[name] = role
    db.flush()

    for name in EXPENSE_CATEGORIES:
        _get_or_create(db, ExpenseCategory, {"name": name})

    for key, value in SETTING_DEFAULTS.items():
        if db.get(ShopSetting, key) is None:
            db.add(ShopSetting(key=key, value=value))

    if db.execute(select(User).limit(1)).first() is None:
        db.add(User(name="Administrator", email=settings.admin_email.lower(),
                    password_hash=hash_password(settings.admin_password),
                    role_id=roles["admin"].id, is_active=True))
        created["admin"] = 1

    categories = {}
    for name in CATEGORIES:
        exists = db.execute(select(Category).filter_by(name=name)).first() is not None
        categories[name] = _get_or_create(db, Category, {"name": name})
        created["categories"] += 0 if exists else 1

    brands = {name: _get_or_create(db, Brand, {"name": name}) for name in BRANDS}

    for name, cat, brand, unit, gst, min_stock, variants in PRODUCTS:
        if db.execute(select(Product).filter_by(name=name)).first():
            continue
        product = Product(name=name, description="", category_id=categories[cat].id,
                          brand_id=brands[brand].id, unit=unit, gst_percent=Decimal(gst),
                          min_stock=Decimal(min_stock), is_active=True)
        db.add(product)
        db.flush()
        for sku, size, color, buy, sell, mrp, stock in variants:
            db.add(ProductVariant(
                product_id=product.id, sku=sku, size=size, color=color,
                purchase_price=Decimal(buy), selling_price=Decimal(sell), mrp=Decimal(mrp),
                current_stock=Decimal("0"), is_active=True))
        created["products"] += 1
        # Opening stock goes through the stock engine so it is recorded in the movement ledger.
        db.flush()
        changes = []
        for sku, _s, _c, _b, _sell, _m, stock in variants:
            variant = db.execute(select(ProductVariant).filter_by(sku=sku)).scalar_one()
            changes.append(StockChange(variant_id=variant.id, movement_type="opening_stock",
                                       quantity=Decimal(stock), reason="Opening stock"))
        apply_stock_changes(db, changes, user_id=None, when=utcnow())

    for name, contact, phone in SUPPLIERS:
        _get_or_create(db, Supplier, {"name": name},
                       {"contact_person": contact, "phone": phone, "is_active": True})

    # Walk-in sales need no customer row; a named sample wholesale and retail customer are added.
    for name, ctype, mobile, opening in CUSTOMERS:
        _get_or_create(db, Customer, {"name": name},
                       {"customer_type": ctype, "mobile": mobile,
                        "opening_balance": Decimal(opening), "opening_due": Decimal(opening),
                        "is_active": True})

    for code, name, designation, salary in EMPLOYEES:
        _get_or_create(db, Employee, {"employee_code": code},
                       {"name": name, "designation": designation, "joining_date": date(2026, 1, 1),
                        "monthly_salary": Decimal(salary), "status": "active"})

    db.commit()
    return created


def main() -> None:
    settings = get_settings()
    print(f"Seeding database (admin login: {settings.admin_email})")
    session = get_session_factory()()
    try:
        result = seed(session)
    finally:
        session.close()
    print("Seed complete:", result)


if __name__ == "__main__":
    main()
