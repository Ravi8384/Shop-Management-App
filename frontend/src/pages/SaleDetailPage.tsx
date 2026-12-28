import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Button, Card, ErrorBox, Field, Loading, PageHeader, SelectInput, StatTile, TextInput } from "../components/ui";
import { DataTable, type Column } from "../components/DataTable";
import { useFetch } from "../hooks/useFetch";
import { api, errorMessage, fieldErrors } from "../services/api";
import { label, money, quantity, shortDate } from "../utils/format";
import { InvoiceButton, StatusBadge } from "./ModulePages";

interface SaleLine {
  id: string;
  sku: string;
  product_name: string;
  quantity: string;
  returned_quantity: string;
  unit_price: string;
  discount_amount: string;
  gst_percent: string;
  line_total: string;
}

interface SalePayment {
  id: string;
  payment_number: string;
  payment_date: string;
  method: string;
  reference_number: string;
  amount_applied: string;
}

interface SaleReturn {
  id: string;
  return_number: string;
  return_date: string;
  refund_mode: string;
  refund_amount: string;
  reason: string;
}

interface SaleDetail {
  id: string;
  invoice_number: string;
  sale_date: string;
  status: string;
  payment_status: string;
  pricing_mode: string;
  customer_id: string | null;
  customer_name: string;
  customer: { id: string; name: string; mobile: string } | null;
  taxable_total: string;
  gst_total: string;
  grand_total: string;
  paid_amount: string;
  outstanding_amount: string;
  lines: SaleLine[];
  payments: SalePayment[];
  returns: SaleReturn[];
}

interface ReturnDraft {
  quantity: string;
  condition: "saleable" | "damaged";
}

/** One bill: items, payments with dates, returns, and a form to return items after the sale. */
export function SaleDetailPage() {
  const { id } = useParams();
  const { data: sale, error, loading, refetch } = useFetch<SaleDetail>(id ? `/sales/${id}` : null);

  const [drafts, setDrafts] = useState<Record<string, ReturnDraft>>({});
  const [refundMode, setRefundMode] = useState<"refund" | "credit">("refund");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [fieldMessages, setFieldMessages] = useState<Record<string, string>>({});
  const [done, setDone] = useState<string | null>(null);

  if (loading && !sale) return <Loading label="Loading invoice..." />;
  if (error) return <><ErrorBox message={error} /><Link className="text-sm text-brand-700 underline" to="/sales">Back to sales</Link></>;
  if (!sale) return null;

  const remainingFor = (line: SaleLine) => Number(line.quantity) - Number(line.returned_quantity);
  const returnable = sale.status === "confirmed" ? sale.lines.filter((l) => remainingFor(l) > 0) : [];
  const canCredit = sale.customer_id !== null;

  function draftFor(lineId: string): ReturnDraft {
    return drafts[lineId] ?? { quantity: "0", condition: "saleable" };
  }

  function setDraft(lineId: string, patch: Partial<ReturnDraft>) {
    setDrafts((prev) => ({ ...prev, [lineId]: { ...draftFor(lineId), ...patch } }));
  }

  async function submitReturn() {
    setFormError(null);
    setFieldMessages({});
    setDone(null);
    const chosen = returnable
      .map((line) => ({ line, draft: draftFor(line.id) }))
      .filter(({ draft }) => Number(draft.quantity) > 0);
    if (chosen.length === 0) {
      setFormError("Enter a quantity for at least one item to return.");
      return;
    }
    for (const { line, draft } of chosen) {
      if (!/^\d+(\.\d{1,3})?$/.test(draft.quantity)) {
        setFormError(`Enter a valid quantity for ${line.sku}.`);
        return;
      }
      if (Number(draft.quantity) > remainingFor(line)) {
        setFormError(`You can return at most ${quantity(remainingFor(line))} of ${line.sku}.`);
        return;
      }
    }
    if (reason.trim().length < 3) {
      setFormError("Write the reason for the return (at least 3 characters).");
      return;
    }
    setSaving(true);
    try {
      await api.post(`/sales/${sale!.id}/returns`, {
        reason: reason.trim(),
        refund_mode: refundMode,
        items: chosen.map(({ line, draft }) => ({
          sale_item_id: line.id,
          quantity: draft.quantity,
          condition: draft.condition,
        })),
      });
      setDrafts({});
      setReason("");
      setDone("Return saved. Stock and the bill have been updated.");
      refetch();
    } catch (err) {
      setFormError(errorMessage(err));
      setFieldMessages(fieldErrors(err));
    } finally {
      setSaving(false);
    }
  }

  const lineColumns: Column<SaleLine>[] = [
    { key: "item", header: "Item", render: (l) => <><p className="font-medium">{l.product_name}</p><p className="text-xs text-slate-500">{l.sku}</p></> },
    { key: "qty", header: "Sold", render: (l) => quantity(l.quantity), className: "text-right" },
    { key: "ret", header: "Returned", render: (l) => quantity(l.returned_quantity), className: "text-right" },
    { key: "price", header: "Price", render: (l) => money(l.unit_price), className: "text-right" },
    { key: "gst", header: "GST %", render: (l) => `${quantity(l.gst_percent)}%`, className: "text-right" },
    { key: "total", header: "Amount", render: (l) => money(l.line_total), className: "text-right" },
  ];

  const paymentColumns: Column<SalePayment>[] = [
    { key: "date", header: "Date", render: (p) => shortDate(p.payment_date) },
    { key: "no", header: "Receipt", render: (p) => p.payment_number },
    { key: "amount", header: "Applied", render: (p) => money(p.amount_applied), className: "text-right" },
    { key: "method", header: "Method", render: (p) => label(p.method) },
    { key: "ref", header: "Reference", render: (p) => p.reference_number || "-" },
  ];

  const returnColumns: Column<SaleReturn>[] = [
    { key: "date", header: "Date", render: (r) => shortDate(r.return_date) },
    { key: "no", header: "Return", render: (r) => r.return_number },
    { key: "amount", header: "Amount", render: (r) => money(r.refund_amount), className: "text-right" },
    { key: "mode", header: "Settled as", render: (r) => (r.refund_mode === "credit" ? "Credit on account" : "Cash refund") },
    { key: "reason", header: "Reason", render: (r) => r.reason },
  ];

  return (
    <>
      <PageHeader
        title={`Invoice ${sale.invoice_number}`}
        description={`${shortDate(sale.sale_date)} · ${sale.customer ? sale.customer.name : "Walk-in customer"}`}
        actions={
          <>
            <Link to="/sales"><Button variant="secondary">Back</Button></Link>
            {sale.customer && <Link to={`/customers/${sale.customer.id}`}><Button variant="secondary">Customer statement</Button></Link>}
            <InvoiceButton saleId={sale.id} invoiceNumber={sale.invoice_number} />
          </>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile label="Bill amount" value={money(sale.grand_total)} hint={`GST ${money(sale.gst_total)} included`} />
        <StatTile label="Paid" value={money(sale.paid_amount)} tone="green" />
        <StatTile label="Remaining" value={money(sale.outstanding_amount)} tone={Number(sale.outstanding_amount) > 0 ? "amber" : "green"} />
        <Card title="Status">
          <div className="flex gap-2">
            <StatusBadge value={sale.status} />
            <StatusBadge value={sale.payment_status} />
          </div>
        </Card>
      </div>

      <div className="mt-5 space-y-5">
        <Card title="Items">
          <DataTable rows={sale.lines} columns={lineColumns} rowKey={(l) => l.id} />
        </Card>

        <Card title="Payments">
          <DataTable rows={sale.payments} columns={paymentColumns} rowKey={(p) => p.id} emptyMessage="No payments on this bill." />
        </Card>

        <Card title="Returns">
          <DataTable rows={sale.returns} columns={returnColumns} rowKey={(r) => r.id} emptyMessage="No items returned." />
        </Card>

        {returnable.length > 0 && (
          <Card title="Return items">
            <p className="mb-3 text-sm text-slate-500">
              Enter how many of each item the customer is returning. Saleable items go back to stock; damaged items are written off.
            </p>
            {done && <p className="mb-3 rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{done}</p>}
            <ErrorBox message={formError} />
            {Object.keys(fieldMessages).length > 0 && (
              <ul className="mb-3 list-disc pl-5 text-sm text-red-700">
                {Object.entries(fieldMessages).map(([k, v]) => <li key={k}>{k}: {v}</li>)}
              </ul>
            )}
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50">
                  <tr>
                    <th className="th">Item</th>
                    <th className="th text-right">Can return</th>
                    <th className="th">Return qty</th>
                    <th className="th">Condition</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {returnable.map((line) => (
                    <tr key={line.id}>
                      <td className="td">{line.product_name} <span className="text-xs text-slate-500">{line.sku}</span></td>
                      <td className="td text-right">{quantity(remainingFor(line))}</td>
                      <td className="td w-28">
                        <input className="input" inputMode="decimal" aria-label={`Return quantity for ${line.sku}`}
                          value={draftFor(line.id).quantity} onChange={(e) => setDraft(line.id, { quantity: e.target.value })} />
                      </td>
                      <td className="td w-40">
                        <SelectInput aria-label={`Condition for ${line.sku}`} value={draftFor(line.id).condition}
                          onChange={(e) => setDraft(line.id, { condition: e.target.value as "saleable" | "damaged" })}
                          options={[{ value: "saleable", label: "Good (back to stock)" }, { value: "damaged", label: "Damaged (write off)" }]} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              <Field label="Reason *" hint="For example: wrong size, defective, customer changed mind">
                <TextInput value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
              </Field>
              <Field label="How should the money be settled?">
                <SelectInput
                  value={refundMode}
                  onChange={(e) => setRefundMode(e.target.value as "refund" | "credit")}
                  options={[
                    { value: "refund", label: "Refund cash now (up to the amount paid)" },
                    ...(canCredit ? [{ value: "credit", label: "Keep as credit on the customer's account" }] : []),
                  ]}
                />
              </Field>
            </div>
            <div className="mt-4 flex justify-end">
              <Button disabled={saving} onClick={submitReturn}>{saving ? "Saving return..." : "Save return"}</Button>
            </div>
          </Card>
        )}
      </div>
    </>
  );
}
