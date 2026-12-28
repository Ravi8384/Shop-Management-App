import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Button, Card, ErrorBox, Field, PageHeader, SelectInput, TextInput } from "../components/ui";
import { VariantPicker, type PickedVariant } from "../components/VariantPicker";
import { useFetch } from "../hooks/useFetch";
import { api, errorMessage, fieldErrors } from "../services/api";
import type { Page, Supplier } from "../types";
import { money } from "../utils/format";

/** Adds whole days to a YYYY-MM-DD date and returns YYYY-MM-DD. */
function addDays(isoDate: string, days: number): string {
  const d = new Date(`${isoDate}T00:00:00`);
  d.setDate(d.getDate() + days);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

interface Line {
  variantId: string;
  label: string;
  quantity: string;
  unitPrice: string;
  discount: string;
}

const AMOUNT = /^\d+(\.\d{1,2})?$/;
const QTY = /^\d+(\.\d{1,3})?$/;

/** Creates a purchase as a draft. Stock is added only after the purchase is received from the Purchases list. */
export function PurchaseFormPage() {
  const navigate = useNavigate();
  const suppliers = useFetch<Page<Supplier>>("/suppliers", { page_size: 100, active: true });

  const [supplierId, setSupplierId] = useState("");
  const [purchaseDate, setPurchaseDate] = useState(() => new Date().toISOString().slice(0, 10));
  // Empty means "use the supplier's credit period", which the server applies.
  const [dueDate, setDueDate] = useState("");
  const [invoiceNo, setInvoiceNo] = useState("");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState<Line[]>([]);
  const [requestId] = useState(() => crypto.randomUUID());
  const [error, setError] = useState<string | null>(null);
  const [fieldMessages, setFieldMessages] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  function addPicked(picked: PickedVariant) {
    setLines((prev) =>
      prev.some((l) => l.variantId === picked.variantId)
        ? prev
        : [...prev, { variantId: picked.variantId, label: picked.label, quantity: "1", unitPrice: picked.variant.purchase_price, discount: "0" }],
    );
  }

  function update(variantId: string, patch: Partial<Line>) {
    setLines((prev) => prev.map((l) => (l.variantId === variantId ? { ...l, ...patch } : l)));
  }

  const chosenSupplier = (suppliers.data?.items ?? []).find((s) => s.id === supplierId);
  const creditDays = chosenSupplier?.credit_days ?? 30;
  const suggestedDue = addDays(purchaseDate, creditDays);

  const total = lines.reduce((sum, l) => {
    const q = Number(l.quantity) || 0;
    const p = Number(l.unitPrice) || 0;
    const d = Number(l.discount) || 0;
    return sum + Math.max(0, q * p - d);
  }, 0);

  function validate(): string | null {
    if (!supplierId) return "Choose a supplier.";
    if (lines.length === 0) return "Add at least one product.";
    for (const l of lines) {
      if (!QTY.test(l.quantity) || Number(l.quantity) <= 0) return `Enter a valid quantity for ${l.label}.`;
      if (!AMOUNT.test(l.unitPrice)) return `Enter a valid purchase price for ${l.label}.`;
      if (!AMOUNT.test(l.discount || "0")) return `Enter a valid discount for ${l.label}.`;
    }
    return null;
  }

  async function save() {
    setError(null);
    setFieldMessages({});
    const problem = validate();
    if (problem) {
      setError(problem);
      return;
    }
    setSaving(true);
    try {
      await api.post("/purchases", {
        supplier_id: supplierId,
        purchase_date: purchaseDate,
        due_date: dueDate || null,
        supplier_invoice_no: invoiceNo.trim(),
        notes: notes.trim(),
        items: lines.map((l) => ({
          variant_id: l.variantId,
          quantity: l.quantity,
          unit_price: l.unitPrice,
          discount_amount: l.discount || "0",
        })),
        client_request_id: requestId,
      });
      navigate("/purchases", { replace: true });
    } catch (err) {
      setError(errorMessage(err));
      setFieldMessages(fieldErrors(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <PageHeader
        title="New purchase"
        description="Saved as a draft. Open the Purchases list and press Receive once the goods arrive. Stock increases only then."
        actions={<Link to="/purchases"><Button variant="secondary">Back</Button></Link>}
      />
      <ErrorBox message={error} />
      {Object.keys(fieldMessages).length > 0 && (
        <ul className="mb-4 list-disc pl-5 text-sm text-red-700">
          {Object.entries(fieldMessages).map(([k, v]) => <li key={k}>{k}: {v}</li>)}
        </ul>
      )}

      <div className="grid gap-5 xl:grid-cols-3">
        <div className="space-y-5 xl:col-span-2">
          <Card title="Add products">
            <VariantPicker onPick={addPicked} />
            <p className="mt-2 text-xs text-slate-500">Prices default to each variant's purchase price. Change them if the supplier bill differs.</p>
          </Card>

          <Card title={`Items (${lines.length})`}>
            {lines.length === 0 ? (
              <p className="py-6 text-center text-sm text-slate-500">No items yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-sm">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="th">Item</th>
                      <th className="th">Qty</th>
                      <th className="th">Purchase price</th>
                      <th className="th">Discount</th>
                      <th className="th text-right">Amount</th>
                      <th className="th" />
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {lines.map((l) => {
                      const amount = Math.max(0, (Number(l.quantity) || 0) * (Number(l.unitPrice) || 0) - (Number(l.discount) || 0));
                      return (
                        <tr key={l.variantId}>
                          <td className="td">{l.label}</td>
                          <td className="td w-24">
                            <input className="input" inputMode="decimal" value={l.quantity} aria-label={`Quantity for ${l.label}`}
                              onChange={(e) => update(l.variantId, { quantity: e.target.value })} />
                          </td>
                          <td className="td w-32">
                            <input className="input" inputMode="decimal" value={l.unitPrice} aria-label={`Price for ${l.label}`}
                              onChange={(e) => update(l.variantId, { unitPrice: e.target.value })} />
                          </td>
                          <td className="td w-28">
                            <input className="input" inputMode="decimal" value={l.discount} aria-label={`Discount for ${l.label}`}
                              onChange={(e) => update(l.variantId, { discount: e.target.value })} />
                          </td>
                          <td className="td text-right">{money(amount)}</td>
                          <td className="td">
                            <button className="text-xs text-red-700 underline" onClick={() => setLines((p) => p.filter((x) => x.variantId !== l.variantId))}>
                              Remove
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>

        <div className="space-y-5">
          <Card title="Supplier bill">
            <div className="space-y-4">
              <Field label="Supplier *">
                <SelectInput
                  value={supplierId}
                  onChange={(e) => setSupplierId(e.target.value)}
                  placeholder="Choose a supplier"
                  options={(suppliers.data?.items ?? []).map((s) => ({ value: s.id, label: s.name }))}
                />
              </Field>
              <Field label="Bill date *">
                <TextInput type="date" value={purchaseDate} onChange={(e) => setPurchaseDate(e.target.value)} />
              </Field>
              <Field label="Payment due date" hint={`Leave as is to pay in ${creditDays} days from the bill date.`}>
                <TextInput type="date" value={dueDate || suggestedDue} onChange={(e) => setDueDate(e.target.value)} />
              </Field>
              <Field label="Supplier invoice no.">
                <TextInput value={invoiceNo} onChange={(e) => setInvoiceNo(e.target.value)} maxLength={60} />
              </Field>
              <Field label="Notes">
                <TextInput value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={2000} />
              </Field>
            </div>
            <div className="mt-5 flex justify-between border-t border-slate-200 pt-4 text-base font-semibold">
              <span>Estimated total</span>
              <span>{money(total)}</span>
            </div>
            <p className="mt-1 text-xs text-slate-500">GST is calculated by the server when the purchase is saved.</p>
            <Button className="mt-4 w-full" disabled={saving} onClick={save}>
              {saving ? "Saving..." : "Save as draft"}
            </Button>
          </Card>
        </div>
      </div>
    </>
  );
}
