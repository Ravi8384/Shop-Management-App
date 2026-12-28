import { Link, useParams } from "react-router-dom";
import { Badge, Button, Card, ErrorBox, Loading, PageHeader, StatTile } from "../components/ui";
import { DataTable, type Column } from "../components/DataTable";
import { useFetch } from "../hooks/useFetch";
import { label, money, quantity, shortDate } from "../utils/format";
import { StatusBadge } from "./ModulePages";

interface PurchaseLine {
  id: string;
  sku: string;
  product_name: string;
  quantity: string;
  returned_quantity: string;
  unit_price: string;
  discount_amount: string;
  gst_percent: string;
  taxable_amount: string;
  gst_amount: string;
  line_total: string;
}

interface PurchaseDetail {
  id: string;
  purchase_number: string;
  supplier_id: string;
  supplier_name: string;
  supplier_invoice_no: string;
  purchase_date: string;
  due_date: string | null;
  status: string;
  discount_total: string;
  taxable_total: string;
  gst_total: string;
  total_amount: string;
  paid_amount: string;
  outstanding_amount: string;
  payment_status: string;
  received_at: string | null;
  notes: string;
  lines: PurchaseLine[];
  payments: { id: string; payment_number: string; payment_date: string; method: string; reference_number: string; amount_applied: string }[];
  returns: { id: string; return_number: string; return_date: string; reason: string; total_amount: string }[];
}

/** One bill with every item bought on it, its tax and totals, and the payments and returns against it. */
export function PurchaseDetailPage() {
  const { id } = useParams();
  const { data, error, loading } = useFetch<PurchaseDetail>(id ? `/purchases/${id}` : null);

  if (loading && !data) return <Loading label="Loading bill..." />;
  if (error) return <><ErrorBox message={error} /><Link className="text-sm text-brand-700 underline" to="/suppliers">Back to suppliers</Link></>;
  if (!data) return null;

  const remaining = Number(data.outstanding_amount) > 0;
  const lineColumns: Column<PurchaseLine>[] = [
    { key: "sku", header: "SKU", render: (l) => l.sku },
    { key: "product", header: "Product", render: (l) => l.product_name },
    { key: "qty", header: "Qty", render: (l) => <span>{quantity(l.quantity)}{Number(l.returned_quantity) > 0 && <span className="text-xs text-slate-500"> ({quantity(l.returned_quantity)} returned)</span>}</span>, className: "text-right" },
    { key: "rate", header: "Rate", render: (l) => money(l.unit_price), className: "text-right" },
    { key: "disc", header: "Discount", render: (l) => money(l.discount_amount), className: "text-right" },
    { key: "taxable", header: "Taxable", render: (l) => money(l.taxable_amount), className: "text-right" },
    { key: "gst", header: "GST", render: (l) => `${Number(l.gst_percent)}% · ${money(l.gst_amount)}`, className: "text-right" },
    { key: "total", header: "Line total", render: (l) => <span className="font-medium">{money(l.line_total)}</span>, className: "text-right" },
  ];

  return (
    <>
      <PageHeader
        title={`Bill ${data.purchase_number}`}
        description={`${data.supplier_name}${data.supplier_invoice_no ? ` · supplier invoice ${data.supplier_invoice_no}` : ""} · bill date ${shortDate(data.purchase_date)}`}
        actions={
          <>
            <Link to={`/suppliers/${data.supplier_id}`}><Button variant="secondary">Back to supplier</Button></Link>
            <Link to={`/suppliers/${data.supplier_id}/statement`}><Button variant="secondary">Statement</Button></Link>
            <Link to="/payments/new"><Button>Pay supplier</Button></Link>
          </>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile label="Bill amount" value={money(data.total_amount)} hint={`Taxable ${money(data.taxable_total)} + GST ${money(data.gst_total)}`} />
        <StatTile label="Paid" value={money(data.paid_amount)} tone="green" />
        <StatTile label="Remaining" value={money(data.outstanding_amount)} tone={remaining ? "amber" : "green"} hint={data.due_date ? `Due ${shortDate(data.due_date)}` : undefined} />
        <StatTile label="Status" value={data.status === "cancelled" ? "Cancelled" : data.status === "draft" ? "Draft" : label(data.payment_status)} tone="slate" />
      </div>

      <div className="mt-5 space-y-5">
        <Card title={`Items bought (${data.lines.length})`}>
          <DataTable rows={data.lines} columns={lineColumns} rowKey={(l) => l.id} emptyMessage="No items on this bill." />
          <div className="mt-4 flex justify-end">
            <dl className="grid grid-cols-[auto,auto] gap-x-6 gap-y-1 text-sm">
              <dt className="text-slate-500">Discount</dt><dd className="text-right">{money(data.discount_total)}</dd>
              <dt className="text-slate-500">Taxable total</dt><dd className="text-right">{money(data.taxable_total)}</dd>
              <dt className="text-slate-500">GST</dt><dd className="text-right">{money(data.gst_total)}</dd>
              <dt className="font-medium">Bill total</dt><dd className="text-right font-medium">{money(data.total_amount)}</dd>
            </dl>
          </div>
        </Card>

        <Card title="Payments against this bill">
          <DataTable
            columns={[
              { key: "date", header: "Date", render: (p) => shortDate(p.payment_date) },
              { key: "no", header: "Receipt", render: (p) => p.payment_number },
              { key: "applied", header: "Applied", render: (p) => money(p.amount_applied), className: "text-right" },
              { key: "method", header: "Method", render: (p) => label(p.method) },
              { key: "ref", header: "Reference", render: (p) => p.reference_number || "-" },
              { key: "edit", header: "", render: (p) => <Link className="text-brand-700 underline" to={`/payments/${p.id}/edit`}>Edit</Link> },
            ]}
            rows={data.payments}
            rowKey={(p) => p.id}
            emptyMessage="Nothing paid on this bill yet."
          />
        </Card>

        {data.returns.length > 0 && (
          <Card title="Goods returned on this bill">
            <DataTable
              rows={data.returns}
              columns={[
                { key: "date", header: "Date", render: (r) => shortDate(r.return_date) },
                { key: "no", header: "Return", render: (r) => r.return_number },
                { key: "amount", header: "Amount", render: (r) => money(r.total_amount), className: "text-right" },
                { key: "reason", header: "Reason", render: (r) => r.reason || "-" },
              ]}
              rowKey={(r) => r.id}
            />
          </Card>
        )}

        {data.notes && <Card title="Notes"><p className="text-sm text-slate-700">{data.notes}</p></Card>}
      </div>
      <p className="mt-4 flex items-center gap-2 text-xs text-slate-500">
        <StatusBadge value={data.status} /> <Badge tone="slate">{data.received_at ? `Received ${shortDate(data.received_at)}` : "Not yet received"}</Badge>
      </p>
    </>
  );
}
