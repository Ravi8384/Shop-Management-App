# Electrical Shop Management System

Full-stack shop management for an electrical retail and wholesale business: products and variants, inventory,
suppliers and purchases, customers and billing (GST inclusive or exclusive), returns, payments and credit,
expenses, staff attendance and salary, warranty tracking, reports, and role-based access.

- **Backend:** Python FastAPI, SQLAlchemy 2, Pydantic 2, Alembic, PostgreSQL, JWT auth (PyJWT)
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, React Router, Axios, Recharts, React Hook Form with Zod

## Roles

| Role    | What they can do |
|---------|------------------|
| admin   | Everything, including users, shop settings, audit log, salary and profit reports, expense deletion |
| manager | Catalogue, parties, purchasing, sales, payments, expenses, staff, warranty, operational reports |
| cashier | Create sales and record customer payments, view products and their own sales |

## Setup on Windows (PowerShell)

Prerequisites: Python 3.11+, Node.js 20+, PostgreSQL 14+.

### 1. Create the database

```powershell
psql -U postgres -c "CREATE USER shop WITH PASSWORD 'shop';"
psql -U postgres -c "CREATE DATABASE electrical_shop OWNER shop;"
```

### 2. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env          # then edit JWT_SECRET, ADMIN_EMAIL and ADMIN_PASSWORD
alembic upgrade head            # creates the tables and reference data
python -m app.seed              # creates the admin login and sample master data
uvicorn app.main:app --reload --port 8000
```

API documentation: http://localhost:8000/api/docs

Run the tests:

```powershell
python -m pytest -q tests
```

### 3. Frontend

```powershell
cd frontend
copy .env.example .env
npm install
npm run dev
```

Open http://localhost:5173 and sign in with `ADMIN_EMAIL` / `ADMIN_PASSWORD` from the backend `.env`.
Change the password after first login (My profile).

## Project layout

```
backend/
  app/
    core/        config, security (hashing, JWT), permissions, error shapes
    db/          SQLAlchemy base, sessions, document-number sequences
    models/      SQLAlchemy tables grouped by module
    schemas/     Pydantic request and response models with validation
    services/    business rules: stock engine, billing, purchases, payments, reports
    api/         FastAPI routers (one per module) and dependencies
    utils/       GST and rounding maths, invoice PDF
    seed.py      idempotent seed data
  alembic/       migrations
  tests/         pytest suites
frontend/
  src/
    pages/       one screen per module (plus list/form pages)
    components/  shared table, filter bar, form controls
    layouts/     sidebar, top search, low-stock badge, profile menu
    contexts/    authentication state
    services/    Axios client with bearer token and error helpers
    types/       API response shapes
```

## Business rules that matter

- **Stock** changes only through one engine. Purchases add stock when received, sales and purchase returns remove it,
  and adjustments are logged. Negative stock is never allowed. Each reference (a sale, a receipt) is applied once.
- **Money** is stored with two decimals and sent to the browser as strings. GST is calculated on the discounted
  taxable value; for inclusive pricing the GST is backed out of the price.
- **Transactions:** purchases, sales, returns and payments run inside a single database transaction with row locks
  on the affected variants.
- **Idempotency:** sales, purchases and payments accept a client request id so a double submit cannot post twice.
- **Credit:** a sale can be on credit only for a named customer, within the customer's credit limit.
  Walk-in sales must be paid in full.
- **Overpayment** is kept as an advance only when explicitly allowed; otherwise it is rejected.
- **Expense deletion** requires the admin role.
- **Profit** shown on dashboards and reports is an estimate: sales less cost of goods, before expenses and salaries.

## Deliberately out of scope

Multi-branch, e-commerce, SMS or WhatsApp messaging, payment gateways, advanced payroll, a mobile app, offline sync,
supplier or customer portals, microservices, Kubernetes, AI forecasting, advanced analytics, and integration with
manufacturer warranty systems.

## Status

See `STATUS.md` for exactly what has been run and verified, and what still needs to be done on your machine.
