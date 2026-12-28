import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Button, Card, ErrorBox, Loading, PageHeader, StatTile } from "../components/ui";
import { StatementActions, StatementLedger, downloadStatement, type LedgerRow } from "../components/StatementLedger";
import { fileSlug } from "../utils/csv";
import { DataTable, type Column } from "../components/DataTable";
import { useFetch } from "../hooks/useFetch";
import type { Page, WarrantyRow } from "../types";
import { label, money, shortDate } from "../utils/format";
import { StatusBadge, warrantyColumns } from "./ModulePages";

interface Invoice {
  id: string;
  invoice_number: string;
  sale_date: string;
  status: string;
  payment_status: string;
  grand_total: string;
  paid_amount: string;
  outstanding_amount: string;
}

interface Payment {
  id: string;
  payment_number: string;
  payment_date: string;
  method: string;
  reference_number: string;
  amount: string;
  unallocated_amount: string;
  applied_to_invoice: string | null;
  applied_amount: string | null;
}

interface ReturnRow {
  id: string;
  return_number: string;
  return_date: string;
  invoice_number: string;
  refund_mode: string;
  refund_amount: string;
  reason: string;
}

interface Statement {
  customer: {
    id: string;
    name: string;
    customer_type: string;
    mobile: string;
    email: string;
    gstin: string;
    address: string;
    outstanding: string;
  };
  summary: {
    opening_due: string;
    invoiced: string;
    paid_on_invoices: string;
    remaining_on_invoices: string;
    advance_held: string;
    balance: string;
  };
  invoices: Invoice[];
  payments: Payment[];
  returns: ReturnRow[];
  ledger: LedgerRow[];
  ledger_balance: string;
}

/** A customer's bills with what was paid and what remains, plus payments and returns by date. */
export function CustomerStatementPage() {
  const { id } = useParams();
  const { data, error, loading } = useFetch<Statement>(id ? `/customers/${id}/statement` : null);
  const [warrantyFilter, setWarrantyFilter] = useState("");
  const warranties = useFetch<Page<WarrantyRow>>(id ? "/warranties" : null, {
    customer_id: id,
    validity: warrantyFilter || undefined,
    page_size: 100,
  });

  if (loading && !data) return <Loading label="Loading customer..." />;
  if (error) return <><ErrorBox message={error} /><Link className="text-sm text-brand-700 underline" to="/customers">Back to customers</Link></>;
  if (!data) return null;

  const { customer, summary } = data;
  const warrantyUnits = (warranties.data?.items ?? []).reduce((n, w) => n + w.quantity, 0);
  const owes = Number(summary.balance) > 0;

  const invoiceColumns: Column<Invoice>[] = [
    { key: "no", header: "Invoice", render: (i) => <Link className="font-medium text-brand-700 hover:underline" to={`/sales/${i.id}`}>{i.invoice_number}</Link> },
    { key: "date", header: "Date", render: (i) => shortDate(i.sale_date) },
    { key: "total", header: "Bill amount", render: (i) => money(i.grand_total), className: "text-right" },
    { key: "paid", header: "Paid", render: (i) => money(i.paid_amount), className: "text-right" },
    { key: "remaining", header: "Remaining", render: (i) => <span className={Number(i.outstanding_amount) > 0 ? "font-medium text-amber-700" : ""}>{money(i.outstanding_amount)}</span>, className: "text-right" },
    { key: "pay", header: "Payment", render: (i) => <StatusBadge value={i.payment_status} /> },
    { key: "status", header: "Status", render: (i) => <StatusBadge value={i.status} /> },
  ];

  const paymentColumns: Column<Payment>[] = [
    { key: "date", header: "Date", render: (p) => shortDate(p.payment_date) },
    { key: "no", header: "Receipt", render: (p) => p.payment_number },
    { key: "amount", header: "Amount received", render: (p) => money(p.amount), className: "text-right" },
    { key: "applied", header: "Applied to invoice", render: (p) => (p.applied_to_invoice ? `${p.applied_to_invoice} (${money(p.applied_amount)})` : "Kept as advance") },
    { key: "method", header: "Method", render: (p) => label(p.method) },
    { key: "ref", header: "Reference", render: (p) => p.reference_number || "-" },
  ];

  const returnColumns: Column<ReturnRow>[] = [
    { key: "date", header: "Date", render: (r) => shortDate(r.return_date) },
    { key: "no", header: "Return", render: (r) => r.return_number },
    { key: "invoice", header: "Invoice", render: (r) => r.invoice_number },
    { key: "amount", header: "Amount", render: (r) => money(r.refund_amount), className: "text-right" },
    { key: "mode", header: "Settled as", render: (r) => (r.refund_mode === "credit" ? "Credit on account" : "Cash refund") },
    { key: "reason", header: "Reason", render: (r) => r.reason },
  ];

  return (
    <>
      <PageHeader
        title={customer.name}
        description={`${label(customer.customer_type)} customer${customer.mobile ? ` · ${customer.mobile}` : ""}${customer.gstin ? ` · GSTIN ${customer.gstin}` : ""}`}
        actions={
          <>
            <Link to="/customers"><Button variant="secondary">Back</Button></Link>
            <Link to={`/customers/${customer.id}/edit`}><Button variant="secondary">Edit</Button></Link>
            <Link to="/payments/new"><Button variant="secondary">Record payment</Button></Link>
            <Link to="/sales/new"><Button>New sale</Button></Link>
          </>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile label="Total billed" value={money(summary.invoiced)} hint="After returns" />
        <StatTile label="Paid on bills" value={money(summary.paid_on_invoices)} tone="green" />
        <StatTile
          label={owes ? "Balance due" : "Balance"}
          value={money(summary.balance)}
          tone={owes ? "amber" : "green"}
          hint={Number(summary.advance_held) > 0 ? `Advance held: ${money(summary.advance_held)}` : undefined}
        />
        <StatTile label="Opening balance due" value={money(summary.opening_due)} hint="Owed before this system" />
      </div>

      <div className="mt-5 space-y-5">
        <Card
          title="Statement of account"
          actions={
            <StatementActions
              onDownload={() => downloadStatement(`customer-statement-${fileSlug(customer.name)}-${new Date().toISOString().slice(0, 10)}.csv`, data.ledger)}
            />
          }
        >
          <StatementLedger rows={data.ledger} />
          <p className="mt-3 text-xs text-slate-500">
            Debit is what the customer owes (invoices and cash refunds); credit is what they paid or returned. The last balance ({money(data.ledger_balance)}) is the amount due.
          </p>
        </Card>
        <Card title="Bills">
          <DataTable rows={data.invoices} columns={invoiceColumns} rowKey={(i) => i.id} emptyMessage="No bills yet." />
        </Card>
        <Card title="Warranty items">
          <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
            <div className="min-w-[180px]">
              <label className="mb-1 block text-xs font-medium text-slate-500" htmlFor="warranty-validity">Show</label>
              <select id="warranty-validity" className="input" value={warrantyFilter} onChange={(e) => setWarrantyFilter(e.target.value)}>
                <option value="">All warranties</option>
                <option value="active">Active only</option>
                <option value="expired">Expired only</option>
              </select>
            </div>
            {warranties.data && (
              <p className="text-sm text-slate-600">
                {warrantyUnits} unit{warrantyUnits === 1 ? "" : "s"} under warranty
              </p>
            )}
          </div>
          {warranties.error && <ErrorBox message={warranties.error} />}
          <DataTable
            rows={warranties.data?.items ?? []}
            columns={warrantyColumns(false)}
            rowKey={(w) => w.id}
            emptyMessage={warrantyFilter ? "No warranty items match this filter." : "No products with a warranty were bought by this customer."}
          />
        </Card>
        <Card title="Payments received">
          <DataTable rows={data.payments} columns={paymentColumns} rowKey={(p) => `${p.id}-${p.applied_to_invoice ?? "adv"}`} emptyMessage="No payments yet." />
        </Card>
        <Card title="Returns">
          <DataTable rows={data.returns} columns={returnColumns} rowKey={(r) => r.id} emptyMessage="No returns yet." />
        </Card>
      </div>
      <p className="mt-4 text-xs text-slate-500">Balance uses the same figures as the customer outstanding report. Returns reduce the bill amount.</p>
    </>
  );
}
