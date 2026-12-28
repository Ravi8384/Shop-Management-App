"""Importing this package registers every table on Base.metadata (used by Alembic)."""
from app.models.auth import AuditLog, Role, ShopSetting, User
from app.models.catalog import Brand, Category, Product, ProductVariant, StockMovement
from app.models.parties import Customer, Supplier
from app.models.purchasing import Purchase, PurchaseItem, PurchaseReturn, PurchaseReturnItem
from app.models.selling import Sale, SaleItem, SalesReturn, SalesReturnItem
from app.models.finance import Expense, ExpenseCategory, Payment, PaymentAllocation
from app.models.people import Attendance, Employee, SalaryPayment
from app.models.after_sales import Warranty, WarrantyClaim
from app.models.warranty_returns import SupplierWarrantyReceipt, SupplierWarrantyReturn

__all__ = [
    "AuditLog", "Role", "ShopSetting", "User",
    "Brand", "Category", "Product", "ProductVariant", "StockMovement",
    "Customer", "Supplier",
    "Purchase", "PurchaseItem", "PurchaseReturn", "PurchaseReturnItem",
    "Sale", "SaleItem", "SalesReturn", "SalesReturnItem",
    "Expense", "ExpenseCategory", "Payment", "PaymentAllocation",
    "Attendance", "Employee", "SalaryPayment",
    "Warranty", "WarrantyClaim",
    "SupplierWarrantyReturn", "SupplierWarrantyReceipt",
]
