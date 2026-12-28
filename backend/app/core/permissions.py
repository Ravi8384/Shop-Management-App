"""Role-based access control. Permissions are checked in the API layer on every request."""
from enum import Enum


class Role(str, Enum):
    ADMIN = "admin"
    MANAGER = "manager"
    CASHIER = "cashier"


class Permission(str, Enum):
    MANAGE_STAFF = "manage_staff"            # employees, attendance, salary
    MANAGE_SETTINGS = "manage_settings"      # shop settings, users and roles
    VIEW_FINANCIAL = "view_financial"        # profit, outstanding, expense totals
    MANAGE_CATALOG = "manage_catalog"        # products, categories, brands, stock adjustments
    MANAGE_PARTIES = "manage_parties"        # suppliers and customers (create, edit, deactivate)
    MANAGE_PURCHASES = "manage_purchases"    # purchases, receiving, purchase returns
    MANAGE_SALES = "manage_sales"            # sales returns, cancellations
    CREATE_SALES = "create_sales"            # billing counter
    RECORD_PAYMENTS = "record_payments"      # customer and supplier payments
    MANAGE_EXPENSES = "manage_expenses"
    MANAGE_WARRANTY = "manage_warranty"
    VIEW_OPERATIONAL = "view_operational"    # operational reports and dashboard
    VIEW_CATALOG = "view_catalog"            # read-only products and customers
    VIEW_OWN_SALES = "view_own_sales"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.ADMIN: frozenset(Permission),
    Role.MANAGER: frozenset({
        Permission.MANAGE_CATALOG, Permission.MANAGE_PARTIES, Permission.MANAGE_PURCHASES,
        Permission.MANAGE_SALES, Permission.CREATE_SALES, Permission.RECORD_PAYMENTS,
        Permission.MANAGE_EXPENSES, Permission.MANAGE_WARRANTY, Permission.VIEW_OPERATIONAL,
        Permission.VIEW_CATALOG,
    }),
    Role.CASHIER: frozenset({
        Permission.CREATE_SALES, Permission.RECORD_PAYMENTS, Permission.VIEW_CATALOG,
        Permission.VIEW_OWN_SALES,
    }),
}


def has_permission(role: str, permission: Permission) -> bool:
    try:
        return permission in ROLE_PERMISSIONS[Role(role)]
    except ValueError:
        return False
