# Build status

## Verified in the build environment

- Backend pure logic: GST and rounding, proportional allocation, outstanding and payment-status rules,
  and request validation (`backend/tests`). 30 tests pass.
- All backend modules compile, and the static type check reports no errors in application code.
- Invoice PDF generation produces a valid PDF.
- Frontend sources parse and bundle with esbuild, and every local import resolves.

## Not verified in the build environment (run these on your machine)

- The database layer: SQLAlchemy queries, the Alembic migration, PostgreSQL behaviour (row locks, sequences,
  partial unique index), the seed script, and every API route. The build sandbox could not install FastAPI,
  SQLAlchemy, Alembic or PostgreSQL drivers, and has no PostgreSQL server running.
- Migration `0002_warranty_on_sale.py` (adds `products.warranty_months` and `warranties.sale_item_id`). Run
  `alembic upgrade head` on your database. It is safe on a fresh database too.
- The frontend build (`npm install`, `npm run build`) and a full TypeScript type check. The sandbox had no npm registry
  access, so none of the React router, Axios, Recharts, React Hook Form or Zod packages could be installed.
- Service-level and API workflow tests (sale, return, purchase receive, payment allocation). These are not yet written.

## Known gaps

- Create and edit forms exist for: products, new sales (point of sale), customers, suppliers, employees, salary
  payments, attendance, expenses (create and delete; there is no single-expense edit endpoint yet), payments,
  purchases (create as draft, then Receive or Cancel from the list), warranties, stock adjustments, categories,
  brands, users and shop settings.
- Sale returns are available from the invoice page (`/sales/:id`): choose items and quantities, the condition
  (good or damaged) and how the money is settled (cash refund or credit on account).
- Customer statements (`/customers/:id`) show each bill with paid and remaining amounts, payments by date, returns,
  and the customer's warranty items (filter: all, active, expired).
- Warranties: a product has a warranty period (months, 0 = none). Selling it creates one warranty per whole unit,
  linked to the customer and the invoice line, with purchase date and expiry date. Returning a unit closes one of
  its warranties. The warranty tab shows one row per invoice line, with the quantity (10 switches sold together
  are one row with quantity 10, and returned units are counted separately). Filters: category, validity, claim
  status, expiry date and search. Each unit keeps its own warranty number, so claims still work per unit.
- Cancelling an invoice closes its warranties.
- Supplier bills: each supplier has a credit period (default 30 days). A purchase gets a payment due date from it
  (the bill date plus the credit period), and the date can be changed on the purchase. The supplier page
  (`/suppliers/:id`) lists every bill with paid, remaining, due date and status (paid, due soon, overdue),
  plus the payments made. The purchases list can be filtered to open or overdue bills.
- Migration `0003_supplier_credit_and_bill_due_dates.py` adds `suppliers.credit_days` and `purchases.due_date`,
  and fills due dates for existing bills.
- Payments to suppliers: in the Record payment form, choosing a supplier shows only that supplier's open bills
  in "Bill to pay". Leaving it empty pays the oldest open bills first, as before.
- Payments can be corrected after they are recorded (Edit on the payments list or on the supplier page). The
  correction undoes the old allocations (restoring the bills and any opening balance), then applies the new amount
  in one transaction and writes an audit entry with the old and new amount. The customer or supplier cannot be changed.
- Warranty items with a supplier: on the supplier page, "Send items to supplier" takes units out of stock
  (movement `supplier_warranty_out`). "Receive back" can take all or part of them and adds them to stock again
  (movement `supplier_warranty_in`). Each receipt is recorded separately. No money moves on this list, so the supplier
  balance is unchanged. Quantities cannot exceed what is still with the supplier.
- Statements with a running balance: `/suppliers/:id/statement` and the "Statement of account" section on
  `/customers/:id`. Each lists the opening balance, every bill (debit), return and cash refund, and every payment
  (credit) in date order, with the payment text saying which bills it paid. Download as CSV (Excel-friendly) or print.
  The closing balance is the amount owed. The arithmetic lives in `app/utils/ledger.py` and is unit tested.
- Bill detail: `/purchases/:id` shows every item on a bill (SKU, product, quantity, returned quantity, rate, discount,
  taxable amount, GST and line total), the payments against it and any returns. Bill numbers on the supplier page link to it.
- Mobile layout: below 768px the sidebar becomes a drawer opened from a menu button in the header (it closes when a
  page is chosen). Data tables show each row as a stacked card with labels; from 768px up they show the full table.
  Dialogs scroll on short screens. Desktop layout is unchanged. Checked by build only; not tested on a real phone.
- Phone text size: on screens under 768px the base size is 15px, the browser no longer enlarges text on its own, form fields are 16px (stops iOS zooming on tap), and page titles and totals are smaller.
- Migration `0004_supplier_warranty_returns.py` adds the `supplier_warranty_returns` and `supplier_warranty_receipts`
  tables and their number sequence.
- Not yet built: warranty claims UI, the audit log screen, and editing a purchase or an expense.
- Editing a payment and supplier warranty returns were checked by compiling, unit tests, pyright and a frontend bundle only; they have not been run against a live database.
- The credit limit has been removed from customers, from credit-sale checks and from reports. The database column
  is still there (unused) because removing it needs a migration; it can be dropped later.
- The audit log has an API endpoint but no screen yet.
- The repositories layer described in the specification is not separate: services query the database directly.
- The initial migration creates tables from the model metadata rather than writing every table by hand.
- The customer and supplier lists narrow results when the "owes money" filter is applied after paging, so the
  reported total can be higher than the rows shown on that page.
- Logout is stateless: the token stays valid until it expires, so the access token lifetime is kept short (8 hours).
- No security scan (HawkScan) was run: the scanner CLI and its API key are not available in this environment.
