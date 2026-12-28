import { Link, useParams } from "react-router-dom";
import { Badge, Button, Card, ErrorBox, Loading, PageHeader, StatTile } from "../components/ui";
import { DataTable, type Column } from "../components/DataTable";
import { useFetch } from "../hooks/useFetch";
import type { Supplier, SupplierBill, SupplierBills } from "../types";
import { label, money, shortDate } from "../utils/format";
import { StatusBadge } from "./ModulePages";
import { SupplierWarrantyPanel } from "./SupplierWarrantyPanel";

interface SupplierPayment {
  id: string;
  payment_number: string;
  payment_date: string;
  method: string;
  reference_number: string;
  amount: string;
}

interface SupplierDetail extends Supplier {
  payments: SupplierPayment[];
}

function billStatus(b: SupplierBill) {
  if (b.bill_state === "paid") return <Badge tone="green">Paid</Badge>;
  if (b.bill_state === "overdue") {
    const days = b.days ?? 0;
    return <Badge tone="red">{days} day{days === 1 ? "" : "s"} overdue</Badge>;
  }
  if (b.bill_state === "due_soon") {
    const left = -(b.days ?? 0);
    return <Badge tone="amber">{left === 0 ? "Due today" : `Due in ${left} day${left === 1 ? "" : "s"}`}</Badge>;
  }
  return <Badge tone="slate">{b.due_date ? "Not due yet" : "No due date"}</Badge>;
}

/** One supplier: every bill with its paid and remaining amounts and due date, plus the payments made. */
export function SupplierBillsPage() {
  const { id } = useParams();
  const supplier = useFetch<SupplierDetail>(id ? `/suppliers/${id}` : null);
  const bills = useFetch<SupplierBills>(id ? `/suppliers/${id}/bills` : null, { page_size: 200 });

  if (supplier.loading && !supplier.data) return <Loading label="Loading supplier..." />;
  if (supplier.error) {
    return (
      <>
        <ErrorBox message={supplier.error} />
        <Link className="text-sm text-brand-700 underline" to="/suppliers">Back to suppliers</Link>
      </>
    );
  }
  if (!supplier.data) return null;

  const s = supplier.data;
  const summary = bills.data?.summary;
  const owes = Number(s.outstanding) > 0;

  const billColumns: Column<SupplierBill>[] = [
    { key: "no", header: "Bill no.", render: (b) => <Link className="font-medium text-brand-700 hover:underline" to={`/purchases/${b.id}`}>{b.purchase_number}</Link> },
    { key: "invoice", header: "Supplier invoice", render: (b) => b.supplier_invoice_no || "-" },
    { key: "date", header: "Bill date", render: (b) => shortDate(b.purchase_date) },
    { key: "due", header: "Due date", render: (b) => (b.due_date ? shortDate(b.due_date) : "-") },
    { key: "total", header: "Bill amount", render: (b) => money(b.total_amount), className: "text-right" },
    { key: "paid", header: "Paid", render: (b) => money(b.paid_amount), className: "text-right" },
    {
      key: "remaining", header: "Remaining",
      render: (b) => <span className={Number(b.outstanding_amount) > 0 ? "font-medium text-amber-700" : ""}>{money(b.outstanding_amount)}</span>,
      className: "text-right",
    },
    { key: "status", header: "Due status", render: (b) => (b.status === "cancelled" ? <StatusBadge value="cancelled" /> : billStatus(b)) },
    { key: "pay", header: "Payment", render: (b) => <StatusBadge value={b.payment_status} /> },
  ];

  const paymentColumns: Column<SupplierPayment>[] = [
    { key: "date", header: "Date", render: (p) => shortDate(p.payment_date) },
    { key: "no", header: "Receipt", render: (p) => p.payment_number },
    { key: "amount", header: "Amount paid", render: (p) => money(p.amount), className: "text-right" },
    { key: "method", header: "Method", render: (p) => label(p.method) },
    { key: "ref", header: "Reference", render: (p) => p.reference_number || "-" },
    { key: "edit", header: "", render: (p) => <Link className="text-brand-700 underline" to={`/payments/${p.id}/edit`}>Edit</Link> },
  ];

  return (
    <>
      <PageHeader
        title={s.name}
        description={`Credit period ${s.credit_days} days${s.phone ? ` · ${s.phone}` : ""}${s.gstin ? ` · GSTIN ${s.gstin}` : ""}`}
        actions={
          <>
            <Link to="/suppliers"><Button variant="secondary">Back</Button></Link>
            <Link to={`/suppliers/${s.id}/statement`}><Button variant="secondary">Statement</Button></Link>
            <Link to={`/suppliers/${s.id}/edit`}><Button variant="secondary">Edit</Button></Link>
            <Link to="/payments/new"><Button variant="secondary">Pay supplier</Button></Link>
            <Link to="/purchases/new"><Button>New purchase</Button></Link>
          </>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile label="Total billed" value={money(summary?.billed ?? "0")} hint="Received bills, after returns" />
        <StatTile label="Paid on bills" value={money(summary?.paid ?? "0")} tone="green" />
        <StatTile
          label={owes ? "We owe" : "Settled"}
          value={money(s.outstanding)}
          tone={owes ? "amber" : "green"}
          hint="Bills plus any opening balance"
        />
        <StatTile
          label="Overdue"
          value={money(summary?.overdue ?? "0")}
          tone={Number(summary?.overdue ?? 0) > 0 ? "red" : "slate"}
          hint="Unpaid after the due date"
        />
      </div>

      <div className="mt-5 space-y-5">
        <Card title={`Bills${bills.data ? ` (${bills.data.total})` : ""}`}>
          <ErrorBox message={bills.error} />
          <DataTable
            rows={bills.data?.items ?? []}
            columns={billColumns}
            rowKey={(b) => b.id}
            loading={bills.loading && !bills.data}
            emptyMessage="No bills from this supplier yet."
          />
        </Card>
        <Card title="Payments made">
          <DataTable
            rows={s.payments}
            columns={paymentColumns}
            rowKey={(p) => p.id}
            emptyMessage="No payments to this supplier yet."
          />
        </Card>
        <SupplierWarrantyPanel supplierId={s.id} />
      </div>
      <p className="mt-4 text-xs text-slate-500">
        A bill is overdue when it is still unpaid after its due date. The due date is the bill date plus the supplier's credit period, unless a different date was entered on the purchase.
      </p>
    </>
  );
}
