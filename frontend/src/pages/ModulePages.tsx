import { useState } from "react";
import { Link } from "react-router-dom";
import type { Column } from "../components/DataTable";
import type { FilterDef } from "../components/FilterBar";
import { Badge, Button, ErrorBox } from "../components/ui";
import { useAuth } from "../contexts/AuthContext";
import { ResourceListPage } from "./ResourceListPage";
import { useFetch } from "../hooks/useFetch";
import { api, errorMessage } from "../services/api";
import type { Category, WarrantyRow } from "../types";
import { label, money, quantity, shortDate } from "../utils/format";

// ---- shared helpers ----------------------------------------------------------

const PAYMENT_OPTIONS = [
  { value: "cash", label: "Cash" },
  { value: "upi", label: "UPI" },
  { value: "card", label: "Card" },
  { value: "bank_transfer", label: "Bank transfer" },
];

const STATUS_TONE: Record<string, "green" | "amber" | "red" | "slate" | "blue"> = {
  paid: "green",
  received: "green",
  confirmed: "green",
  active: "green",
  in_stock: "green",
  present: "green",
  partial: "amber",
  draft: "amber",
  low_stock: "amber",
  half_day: "amber",
  unpaid: "red",
  out_of_stock: "red",
  cancelled: "red",
  absent: "red",
  inactive: "slate",
};

export function StatusBadge({ value }: { value: string }) {
  return <Badge tone={STATUS_TONE[value] ?? "blue"}>{label(value)}</Badge>;
}

/** Downloads a file that needs the bearer token (plain links cannot send it). */
async function downloadWithAuth(path: string, filename: string) {
  const { data } = await api.get<Blob>(path, { responseType: "blob" });
  const url = URL.createObjectURL(data);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export function InvoiceButton({ saleId, invoiceNumber }: { saleId: string; invoiceNumber: string }) {
  const [error, setError] = useState<string | null>(null);
  return (
    <span className="inline-flex flex-col">
      <Button
        variant="ghost"
        onClick={() => downloadWithAuth(`/sales/${saleId}/invoice.pdf`, `${invoiceNumber}.pdf`).catch((e) => setError(errorMessage(e)))}
      >
        PDF
      </Button>
      {error && <span className="text-xs text-red-600">{error}</span>}
    </span>
  );
}

/** A small action button that calls an endpoint, asks for confirmation, then refreshes the list. */
function RowAction({ label: text, url, method = "post", confirm, onDone, variant = "ghost" }: {
  label: string; url: string; method?: "post" | "delete"; confirm?: string; onDone: () => void;
  variant?: "ghost" | "danger" | "secondary";
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function run() {
    if (confirm && !window.confirm(confirm)) return;
    setBusy(true);
    setError(null);
    try {
      if (method === "delete") await api.delete(url);
      else await api.post(url);
      onDone();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <span className="inline-flex flex-col">
      <Button variant={variant} disabled={busy} onClick={run} className="px-2 py-1 text-xs">
        {busy ? "Please wait..." : text}
      </Button>
      {error && <span className="max-w-[220px] text-xs text-red-600">{error}</span>}
    </span>
  );
}

const dateFilters: FilterDef[] = [
  { name: "date_from", label: "From", type: "date" },
  { name: "date_to", label: "To", type: "date" },
];

// ---- modules -----------------------------------------------------------------

export function InventoryPage() {
  const columns: Column<Record<string, string>>[] = [
    { key: "sku", header: "SKU", render: (r) => r.sku },
    { key: "product", header: "Product", render: (r) => r.product },
    { key: "variant", header: "Size / colour", render: (r) => [r.size, r.color].filter(Boolean).join(" / ") || "-" },
    { key: "stock", header: "Stock", render: (r) => `${quantity(r.current_stock)} ${r.unit}` },
    { key: "min", header: "Minimum", render: (r) => quantity(r.min_stock) },
    { key: "value", header: "Stock value", render: (r) => money(r.stock_value), className: "text-right" },
    { key: "status", header: "Status", render: (r) => <StatusBadge value={r.status} /> },
  ];
  return (
    <ResourceListPage
      title="Inventory"
      description="Current stock by SKU. Stock rises only through received purchases and falls through sales, returns and adjustments."
      endpoint="/inventory"
      columns={columns}
      rowKey={(r) => r.sku}
      actions={<Link to="/inventory/adjust"><Button>Adjust stock</Button></Link>}
      filters={[
        { name: "q", label: "Search", type: "search", placeholder: "Product or SKU" },
        { name: "stock_status", label: "Status", type: "select", options: [
          { value: "in_stock", label: "In stock" }, { value: "low_stock", label: "Low stock" }, { value: "out_of_stock", label: "Out of stock" },
        ] },
      ]}
    />
  );
}

export function CustomersPage() {
  const columns: Column<Record<string, string | number | boolean>>[] = [
    { key: "name", header: "Customer", render: (r) => <Link className="font-medium text-brand-700 hover:underline" to={`/customers/${r.id}`}>{String(r.name)}</Link> },
    { key: "type", header: "Type", render: (r) => <StatusBadge value={String(r.customer_type)} /> },
    { key: "mobile", header: "Mobile", render: (r) => String(r.mobile || "-") },
    { key: "due", header: "Balance due", render: (r) => money(String(r.outstanding)), className: "text-right" },
  ];
  return (
    <ResourceListPage
      title="Customers"
      description="Retail and wholesale customers. Walk-in sales do not need a customer record."
      endpoint="/customers"
      columns={columns}
      actions={<Link to="/customers/new"><Button>Add customer</Button></Link>}
      filters={[
        { name: "q", label: "Search", type: "search", placeholder: "Name, mobile or GSTIN" },
        { name: "customer_type", label: "Type", type: "select", options: [
          { value: "retail", label: "Retail" }, { value: "wholesale", label: "Wholesale" },
          { value: "electrician", label: "Electrician" }, { value: "contractor", label: "Contractor" },
        ] },
        { name: "owing", label: "Balance", type: "select", options: [{ value: "true", label: "Owes money" }, { value: "false", label: "Settled" }] },
      ]}
    />
  );
}

export function SuppliersPage() {
  const columns: Column<Record<string, string | number | boolean>>[] = [
    { key: "name", header: "Supplier", render: (r) => <Link className="font-medium text-brand-700 hover:underline" to={`/suppliers/${r.id}`}>{String(r.name)}</Link> },
    { key: "phone", header: "Phone", render: (r) => String(r.phone || "-") },
    { key: "credit", header: "Credit period", render: (r) => `${r.credit_days ?? 30} days` },
    { key: "due", header: "We owe", render: (r) => money(String(r.outstanding)), className: "text-right" },
    { key: "edit", header: "", render: (r) => <Link className="text-sm text-slate-600 hover:underline" to={`/suppliers/${r.id}/edit`}>Edit</Link> },
  ];
  return (
    <ResourceListPage
      title="Suppliers"
      endpoint="/suppliers"
      columns={columns}
      actions={<Link to="/suppliers/new"><Button>Add supplier</Button></Link>}
      filters={[
        { name: "q", label: "Search", type: "search", placeholder: "Name, phone or GSTIN" },
        { name: "owing", label: "Balance", type: "select", options: [{ value: "true", label: "We owe" }, { value: "false", label: "Settled" }] },
      ]}
    />
  );
}

export function PurchasesPage() {
  const columns = (refresh: () => void): Column<Record<string, string>>[] => [
    { key: "number", header: "Purchase no.", render: (r) => r.purchase_number },
    { key: "date", header: "Bill date", render: (r) => shortDate(r.purchase_date) },
    { key: "supplier", header: "Supplier", render: (r) => r.supplier_name },
    { key: "due", header: "Due date", render: (r) => {
        if (!r.due_date) return "-";
        const overdue = r.status === "received" && Number(r.outstanding_amount) > 0 && r.due_date < todayIso();
        return <span className={overdue ? "font-medium text-red-700" : ""}>{shortDate(r.due_date)}{overdue ? " (overdue)" : ""}</span>;
      } },
    { key: "status", header: "Status", render: (r) => <StatusBadge value={r.status} /> },
    { key: "total", header: "Total", render: (r) => money(r.total_amount), className: "text-right" },
    { key: "payment", header: "Payment", render: (r) => <StatusBadge value={r.payment_status} /> },
    {
      key: "actions",
      header: "",
      render: (r) =>
        r.status === "draft" ? (
          <span className="flex gap-2">
            <RowAction label="Receive" url={`/purchases/${r.id}/receive`} confirm="Receive these goods? Stock will be increased." onDone={refresh} variant="secondary" />
            <RowAction label="Cancel" url={`/purchases/${r.id}/cancel`} confirm="Cancel this draft purchase?" onDone={refresh} variant="danger" />
          </span>
        ) : null,
    },
  ];
  return (
    <ResourceListPage
      title="Purchases"
      description="Drafts add no stock. Press Receive when the goods arrive. A received purchase can only be returned, not edited."
      endpoint="/purchases"
      columns={columns}
      actions={<Link to="/purchases/new"><Button>New purchase</Button></Link>}
      filters={[
        { name: "q", label: "Search", type: "search", placeholder: "Purchase no. or supplier invoice" },
        { name: "status", label: "Status", type: "select", options: [{ value: "draft", label: "Draft" }, { value: "received", label: "Received" }, { value: "cancelled", label: "Cancelled" }] },
        { name: "payment", label: "Payment", type: "select", options: [{ value: "unpaid", label: "Unpaid" }, { value: "partial", label: "Partial" }, { value: "paid", label: "Paid" }] },
        { name: "due", label: "Bills", type: "select", options: [{ value: "open", label: "Open (unpaid)" }, { value: "overdue", label: "Overdue" }] },
        ...dateFilters,
      ]}
    />
  );
}

export function SalesPage() {
  const columns: Column<Record<string, string>>[] = [
    { key: "invoice", header: "Invoice", render: (r) => <Link className="font-medium text-brand-700 hover:underline" to={`/sales/${r.id}`}>{r.invoice_number}</Link> },
    { key: "date", header: "Date", render: (r) => shortDate(r.sale_date) },
    { key: "customer", header: "Customer", render: (r) => r.customer_name },
    { key: "total", header: "Total", render: (r) => money(r.grand_total), className: "text-right" },
    { key: "outstanding", header: "Due", render: (r) => money(r.outstanding_amount), className: "text-right" },
    { key: "status", header: "Status", render: (r) => <StatusBadge value={r.status} /> },
    { key: "pdf", header: "", render: (r) => <InvoiceButton saleId={r.id} invoiceNumber={r.invoice_number} /> },
  ];
  return (
    <ResourceListPage
      title="Sales & billing"
      description="Confirmed invoices, returns and cancellations."
      endpoint="/sales"
      columns={columns}
      actions={<Link to="/sales/new"><Button>New sale</Button></Link>}
      filters={[
        { name: "q", label: "Search", type: "search", placeholder: "Invoice number or customer" },
        { name: "status", label: "Status", type: "select", options: [{ value: "confirmed", label: "Confirmed" }, { value: "cancelled", label: "Cancelled" }] },
        { name: "payment", label: "Payment", type: "select", options: [{ value: "unpaid", label: "Unpaid" }, { value: "partial", label: "Partial" }, { value: "paid", label: "Paid" }] },
        { name: "customer_type", label: "Customer type", type: "select", options: [
          { value: "retail", label: "Retail" }, { value: "wholesale", label: "Wholesale" },
          { value: "electrician", label: "Electrician" }, { value: "contractor", label: "Contractor" },
        ] },
        ...dateFilters,
      ]}
    />
  );
}

export function PaymentsPage() {
  const columns: Column<Record<string, string>>[] = [
    { key: "number", header: "Receipt no.", render: (r) => r.payment_number },
    { key: "date", header: "Date", render: (r) => shortDate(r.payment_date) },
    { key: "party", header: "Party", render: (r) => label(r.party_type) },
    { key: "amount", header: "Amount", render: (r) => money(r.amount), className: "text-right" },
    { key: "advance", header: "Kept as advance", render: (r) => money(r.unallocated_amount), className: "text-right" },
    { key: "method", header: "Method", render: (r) => label(r.method) },
    { key: "ref", header: "Reference", render: (r) => r.reference_number || "-" },
    { key: "edit", header: "", render: (r) => <Link className="text-brand-700 underline" to={`/payments/${r.id}/edit`}>Edit</Link> },
  ];
  return (
    <ResourceListPage
      title="Payments & credit"
      description="Money received from customers and paid to suppliers. Overpayment is kept as an advance only when you choose that."
      endpoint="/payments"
      columns={columns}
      actions={<Link to="/payments/new"><Button>Record payment</Button></Link>}
      filters={[
        { name: "party_type", label: "Party", type: "select", options: [{ value: "customer", label: "Customer" }, { value: "supplier", label: "Supplier" }] },
        { name: "method", label: "Method", type: "select", options: PAYMENT_OPTIONS },
        ...dateFilters,
      ]}
    />
  );
}

export function ExpensesPage() {
  const { hasRole } = useAuth();
  const columns = (refresh: () => void): Column<Record<string, string>>[] => [
    { key: "date", header: "Date", render: (r) => shortDate(r.expense_date) },
    { key: "category", header: "Category", render: (r) => r.category_name },
    { key: "description", header: "Description", render: (r) => r.description },
    { key: "amount", header: "Amount", render: (r) => money(r.amount), className: "text-right" },
    { key: "method", header: "Paid by", render: (r) => label(r.payment_method) },
    {
      key: "actions",
      header: "",
      render: (r) =>
        hasRole("admin") ? (
          <RowAction label="Delete" url={`/expenses/${r.id}`} method="delete" variant="danger" confirm="Delete this expense? This is logged." onDone={refresh} />
        ) : null,
    },
  ];
  return (
    <ResourceListPage
      title="Expenses"
      endpoint="/expenses"
      columns={columns}
      actions={<Link to="/expenses/new"><Button>Add expense</Button></Link>}
      filters={[
        { name: "q", label: "Search", type: "search", placeholder: "Description" },
        ...dateFilters,
      ]}
    />
  );
}

export function EmployeesPage() {
  const columns: Column<Record<string, string>>[] = [
    { key: "code", header: "Code", render: (r) => r.employee_code },
    { key: "name", header: "Name", render: (r) => <Link className="font-medium text-brand-700 hover:underline" to={`/staff/${r.id}/edit`}>{r.name}</Link> },
    { key: "designation", header: "Designation", render: (r) => r.designation || "-" },
    { key: "salary", header: "Monthly salary", render: (r) => money(r.monthly_salary), className: "text-right" },
    { key: "status", header: "Status", render: (r) => <StatusBadge value={r.status} /> },
  ];
  return (
    <ResourceListPage
      title="Staff"
      description="Employee records, attendance and salary payments."
      endpoint="/employees"
      columns={columns}
      actions={
        <>
          <Link to="/staff/attendance"><Button variant="secondary">Mark attendance</Button></Link>
          <Link to="/staff/salary/new"><Button variant="secondary">Pay salary</Button></Link>
          <Link to="/staff/new"><Button>Add employee</Button></Link>
        </>
      }
      filters={[
        { name: "q", label: "Search", type: "search", placeholder: "Name or code" },
        { name: "status", label: "Status", type: "select", options: [{ value: "active", label: "Active" }, { value: "inactive", label: "Inactive" }] },
      ]}
    />
  );
}

/** Today's date as YYYY-MM-DD in the user's own time zone. */
export function todayIso(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function WarrantyValidity({ expiry }: { expiry: string }) {
  const active = expiry >= todayIso();
  return <Badge tone={active ? "green" : "red"}>{active ? "Active" : "Expired"}</Badge>;
}

/** Columns shared by the warranty tab and the customer's warranty list. */
export function warrantyColumns(showCustomer: boolean): Column<WarrantyRow>[] {
  const columns: Column<WarrantyRow>[] = [];
  if (showCustomer) {
    columns.push({
      key: "customer", header: "Customer",
      render: (r) => (r.customer_id
        ? <Link className="font-medium text-brand-700 hover:underline" to={`/customers/${r.customer_id}`}>{r.customer_name}</Link>
        : r.customer_name),
    });
  }
  return [
    ...columns,
    { key: "product", header: "Product", render: (r) => <>{r.product_name}<div className="text-xs text-slate-500">{r.sku}</div></> },
    { key: "category", header: "Category", render: (r) => r.category_name },
    { key: "qty", header: "Qty", className: "text-right", render: (r) => (
      <>
        <span className="font-semibold">{r.quantity}</span>
        {r.returned_quantity > 0 && <div className="text-xs text-slate-500">{r.returned_quantity} returned</div>}
      </>
    ) },
    { key: "purchase", header: "Purchase date", render: (r) => shortDate(r.purchase_date) },
    { key: "expiry", header: "Expiry date", render: (r) => shortDate(r.expiry_date) },
    { key: "validity", header: "Warranty", render: (r) => <WarrantyValidity expiry={r.expiry_date} /> },
    { key: "months", header: "Period", render: (r) => `${r.duration_months} months` },
    { key: "number", header: "Warranty no.", render: (r) => r.warranty_number },
    { key: "serial", header: "Serial no.", render: (r) => r.serial_number || "-" },
    { key: "status", header: "Claim status", render: (r) => (r.status === "mixed" ? "Mixed" : <StatusBadge value={r.status} />) },
  ];
}

export function WarrantyPage() {
  const categories = useFetch<Category[]>("/categories");
  return (
    <ResourceListPage<WarrantyRow>
      title="Warranty"
      description="One row per invoice line: 10 units of the same product sold together show as one row with quantity 10. Claims are handled here; manufacturer systems are not integrated."
      endpoint="/warranties"
      columns={warrantyColumns(true)}
      actions={<Link to="/warranty/new"><Button variant="secondary">Register by hand</Button></Link>}
      filters={[
        { name: "q", label: "Search", type: "search", placeholder: "Customer, product, SKU, warranty no. or serial" },
        { name: "category_id", label: "Category", type: "select", options: (categories.data ?? []).map((c) => ({ value: c.id, label: c.name })) },
        { name: "validity", label: "Warranty", type: "select", options: [
          { value: "active", label: "Active" }, { value: "expired", label: "Expired" },
        ] },
        { name: "status", label: "Claim status", type: "select", options: [
          { value: "registered", label: "Registered" }, { value: "under_review", label: "Under review" },
          { value: "approved", label: "Approved" }, { value: "rejected", label: "Rejected" },
          { value: "repaired", label: "Repaired" }, { value: "replaced", label: "Replaced" }, { value: "closed", label: "Closed" },
        ] },
        { name: "expiring_by", label: "Expiring by", type: "date" },
      ]}
    />
  );
}

export function UsersPage() {
  const columns: Column<Record<string, string | boolean | null>>[] = [
    { key: "name", header: "Name", render: (r) => <Link className="font-medium text-brand-700 hover:underline" to={`/users/${r.id}/edit`}>{String(r.name)}</Link> },
    { key: "email", header: "Email", render: (r) => String(r.email) },
    { key: "role", header: "Role", render: (r) => <StatusBadge value={String(r.role)} /> },
    { key: "active", header: "Can sign in", render: (r) => (r.is_active ? "Yes" : "No") },
    { key: "last", header: "Last sign-in", render: (r) => (r.last_login_at ? shortDate(String(r.last_login_at)) : "Never") },
  ];
  return (
    <ResourceListPage
      title="Users"
      description="Only administrators can see this page."
      endpoint="/users"
      columns={columns}
      actions={<Link to="/users/new"><Button>Add user</Button></Link>}
    />
  );
}

const REPORTS = [
  { path: "/reports/sales", name: "sales", title: "Sales register", dates: true },
  { path: "/reports/sales-by-product", name: "sales-by-product", title: "Sales by product", dates: true },
  { path: "/reports/sales-by-customer", name: "sales-by-customer", title: "Sales by customer", dates: true },
  { path: "/reports/purchases", name: "purchases", title: "Purchase register", dates: true },
  { path: "/reports/purchases-by-supplier", name: "purchases-by-supplier", title: "Purchases by supplier", dates: true },
  { path: "/reports/inventory", name: "inventory", title: "Inventory status", dates: false },
  { path: "/reports/valuation", name: "valuation", title: "Stock valuation", dates: false },
  { path: "/reports/stock-movements", name: "stock-movements", title: "Stock movements", dates: true },
  { path: "/reports/customer-outstanding", name: "customer-outstanding", title: "Customer outstanding", dates: false },
  { path: "/reports/supplier-outstanding", name: "supplier-outstanding", title: "Supplier outstanding", dates: false },
  { path: "/reports/expenses", name: "expenses", title: "Expenses", dates: true },
  { path: "/reports/profit-loss", name: "profit-loss", title: "Profit & loss (estimate)", dates: true },
];

export function ReportsPage() {
  const { hasRole } = useAuth();
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function download(path: string, name: string) {
    setError(null);
    const params: Record<string, string> = { format: "csv" };
    if (dateFrom) params.date_from = dateFrom;
    if (dateTo) params.date_to = dateTo;
    try {
      const { data } = await api.get<Blob>(path, { params, responseType: "blob" });
      const url = URL.createObjectURL(data);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${name}.csv`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  // These reports show cost, profit or balances, so the API allows administrators only.
  const ADMIN_ONLY = ["sales-by-product", "valuation", "customer-outstanding", "supplier-outstanding", "expenses", "profit-loss"];
  const available = REPORTS.filter((r) => !ADMIN_ONLY.includes(r.name) || hasRole("admin"));

  return (
    <>
      <div className="mb-5">
        <h1 className="text-xl font-semibold">Reports</h1>
        <p className="mt-1 text-sm text-slate-500">Download any report as CSV. Profit figures are estimates before expenses and salaries.</p>
      </div>
      <ErrorBox message={error} />
      <div className="mb-4 flex flex-wrap gap-3">
        <div>
          <label className="label" htmlFor="report-from">From</label>
          <input id="report-from" type="date" className="input" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor="report-to">To</label>
          <input id="report-to" type="date" className="input" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        </div>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {available.map((r) => (
          <div key={r.name} className="flex items-center justify-between rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div>
              <p className="font-medium">{r.title}</p>
              {!r.dates && <p className="text-xs text-slate-500">Current position</p>}
            </div>
            <Button variant="secondary" onClick={() => download(r.path, r.name)}>Download CSV</Button>
          </div>
        ))}
      </div>
    </>
  );
}
