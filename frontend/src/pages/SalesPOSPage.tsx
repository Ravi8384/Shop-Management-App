import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Button, Card, ErrorBox, Field, PageHeader, SelectInput, TextInput } from "../components/ui";
import { api, errorMessage, fieldErrors } from "../services/api";
import type { Page, ProductDetail, ProductListItem, Variant } from "../types";
import { money, quantity } from "../utils/format";
import { InvoiceButton } from "./ModulePages";

// ---- types ---------------------------------------------------------------------

interface CustomerOption {
  id: string;
  name: string;
  customer_type: string;
  mobile: string;
  outstanding: string;
}

interface CartLine {
  variant: Variant;
  productName: string;
  gstPercent: string;
  unit: string;
  quantity: string;
  unitPrice: string;
  discount: string;
}

interface SaleResult {
  id: string;
  invoice_number: string;
  grand_total: string;
  outstanding_amount: string;
}

type PricingMode = "exclusive" | "inclusive";

const PAY_METHODS = [
  { value: "cash", label: "Cash" },
  { value: "upi", label: "UPI" },
  { value: "card", label: "Card" },
  { value: "bank_transfer", label: "Bank transfer" },
  { value: "credit", label: "On credit (customer account)" },
];

const NUMBER = /^\d+(\.\d{1,3})?$/;

// ---- money preview -------------------------------------------------------------
// The server calculates the final bill. This preview uses the same rules so the cashier sees the amount in advance.

function round2(n: number): number {
  return Math.round((n + Number.EPSILON) * 100) / 100;
}

export function previewLine(line: CartLine, mode: PricingMode) {
  const qty = Number(line.quantity) || 0;
  const price = Number(line.unitPrice) || 0;
  const discount = Number(line.discount) || 0;
  const gstRate = (Number(line.gstPercent) || 0) / 100;
  const gross = qty * price - discount;
  if (mode === "exclusive") {
    const taxable = round2(gross);
    const gst = round2(taxable * gstRate);
    return { taxable, gst, total: round2(taxable + gst) };
  }
  const total = round2(gross);
  const taxable = round2(total / (1 + gstRate));
  return { taxable, gst: round2(total - taxable), total };
}

// ---- page ----------------------------------------------------------------------

export function SalesPOSPage() {
  const [productQuery, setProductQuery] = useState("");
  const [productResults, setProductResults] = useState<ProductListItem[]>([]);
  const [activeProduct, setActiveProduct] = useState<ProductDetail | null>(null);
  const [searching, setSearching] = useState(false);

  const [customerQuery, setCustomerQuery] = useState("");
  const [customerResults, setCustomerResults] = useState<CustomerOption[]>([]);
  const [customer, setCustomer] = useState<CustomerOption | null>(null);

  const [cart, setCart] = useState<CartLine[]>([]);
  const [mode, setMode] = useState<PricingMode>("exclusive");
  const [method, setMethod] = useState<string>("cash");
  const [paidInput, setPaidInput] = useState("");
  const [reference, setReference] = useState("");
  const [notes, setNotes] = useState("");

  // One id per bill. Re-submitting the same bill after a network error cannot create a second sale.
  const [requestId, setRequestId] = useState(() => crypto.randomUUID());
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldMessages, setFieldMessages] = useState<Record<string, string>>({});
  const [result, setResult] = useState<SaleResult | null>(null);

  // Product search, debounced.
  useEffect(() => {
    const q = productQuery.trim();
    if (q.length < 2) {
      setProductResults([]);
      return;
    }
    setSearching(true);
    const timer = setTimeout(() => {
      api
        .get<Page<ProductListItem>>("/products", { params: { q, active: true, page_size: 10 } })
        .then((r) => setProductResults(r.data.items))
        .catch((e) => setError(errorMessage(e)))
        .finally(() => setSearching(false));
    }, 250);
    return () => clearTimeout(timer);
  }, [productQuery]);

  // Customer search, debounced. Walk-in is the default when no customer is chosen.
  useEffect(() => {
    const q = customerQuery.trim();
    if (q.length < 2) {
      setCustomerResults([]);
      return;
    }
    const timer = setTimeout(() => {
      api
        .get<Page<CustomerOption>>("/customers", { params: { q, active: true, page_size: 8 } })
        .then((r) => setCustomerResults(r.data.items))
        .catch(() => setCustomerResults([]));
    }, 250);
    return () => clearTimeout(timer);
  }, [customerQuery]);

  async function openProduct(item: ProductListItem) {
    setError(null);
    try {
      const { data } = await api.get<ProductDetail>(`/products/${item.id}`);
      setActiveProduct(data);
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  function addVariant(product: ProductDetail, variant: Variant) {
    setResult(null);
    setCart((lines) => {
      const existing = lines.find((l) => l.variant.id === variant.id);
      if (existing) {
        return lines.map((l) =>
          l.variant.id === variant.id ? { ...l, quantity: String(Number(l.quantity) + 1) } : l,
        );
      }
      return [
        ...lines,
        {
          variant,
          productName: product.name,
          gstPercent: product.gst_percent,
          unit: product.unit,
          quantity: "1",
          unitPrice: variant.selling_price,
          discount: "0",
        },
      ];
    });
  }

  function updateLine(variantId: string, patch: Partial<CartLine>) {
    setCart((lines) => lines.map((l) => (l.variant.id === variantId ? { ...l, ...patch } : l)));
  }

  function removeLine(variantId: string) {
    setCart((lines) => lines.filter((l) => l.variant.id !== variantId));
  }

  const totals = useMemo(() => {
    const lines = cart.map((l) => ({ line: l, ...previewLine(l, mode) }));
    const taxable = round2(lines.reduce((s, x) => s + x.taxable, 0));
    const gst = round2(lines.reduce((s, x) => s + x.gst, 0));
    const total = round2(lines.reduce((s, x) => s + x.total, 0));
    return { lines, taxable, gst, total };
  }, [cart, mode]);

  const paidValue = paidInput.trim() !== "" ? paidInput.trim() : method === "credit" ? "0" : totals.total.toFixed(2);
  const dueAfterSale = round2(totals.total - (Number(paidValue) || 0));

  function validate(): string | null {
    if (cart.length === 0) return "Add at least one product to the bill.";
    for (const l of cart) {
      if (!NUMBER.test(l.quantity) || Number(l.quantity) <= 0) return `Enter a valid quantity for ${l.variant.sku}.`;
      if (!/^\d+(\.\d{1,2})?$/.test(l.unitPrice)) return `Enter a valid price for ${l.variant.sku}.`;
      if (!/^\d+(\.\d{1,2})?$/.test(l.discount || "0")) return `Enter a valid discount for ${l.variant.sku}.`;
    }
    if (method === "credit" && !customer) return "Choose a customer before selling on credit.";
    if (!/^\d+(\.\d{1,2})?$/.test(paidValue)) return "Enter the amount received as a number.";
    if (method !== "credit" && Number(paidValue) < totals.total) {
      return "Payment is less than the bill. Choose 'On credit' for the balance, or record the full amount.";
    }
    return null;
  }

  async function submit() {
    setError(null);
    setFieldMessages({});
    const problem = validate();
    if (problem) {
      setError(problem);
      return;
    }
    setSubmitting(true);
    try {
      const { data } = await api.post<SaleResult>("/sales", {
        customer_id: customer?.id ?? null,
        pricing_mode: mode,
        items: cart.map((l) => ({
          variant_id: l.variant.id,
          quantity: l.quantity,
          unit_price: l.unitPrice,
          discount_amount: l.discount || "0",
        })),
        payment_method: method,
        amount_paid: paidValue,
        reference_number: reference.trim(),
        notes: notes.trim(),
        client_request_id: requestId,
      });
      setResult(data);
    } catch (err) {
      setError(errorMessage(err));
      setFieldMessages(fieldErrors(err));
    } finally {
      setSubmitting(false);
    }
  }

  function startNewBill() {
    setCart([]);
    setCustomer(null);
    setCustomerQuery("");
    setMethod("cash");
    setPaidInput("");
    setReference("");
    setNotes("");
    setResult(null);
    setError(null);
    setFieldMessages({});
    setRequestId(crypto.randomUUID());
  }

  if (result) {
    return (
      <>
        <PageHeader title="Bill saved" />
        <Card>
          <div className="space-y-3">
            <p className="text-lg font-semibold text-emerald-700">Invoice {result.invoice_number} saved</p>
            <p className="text-sm text-slate-600">
              Total {money(result.grand_total)} · Due {money(result.outstanding_amount)}
            </p>
            <div className="flex flex-wrap gap-2">
              <InvoiceButton saleId={result.id} invoiceNumber={result.invoice_number} />
              <Link to="/sales"><Button variant="secondary">View sales</Button></Link>
              <Button onClick={startNewBill}>New bill</Button>
            </div>
          </div>
        </Card>
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="New sale"
        description="Search products, add variants to the bill, then take payment. Stock is checked when you save."
        actions={<Link to="/sales"><Button variant="secondary">Back to sales</Button></Link>}
      />
      <ErrorBox message={error} />
      {Object.keys(fieldMessages).length > 0 && (
        <ul className="mb-4 list-disc pl-5 text-sm text-red-700">
          {Object.entries(fieldMessages).map(([k, v]) => <li key={k}>{k}: {v}</li>)}
        </ul>
      )}

      <div className="grid gap-5 xl:grid-cols-3">
        {/* Left: products and cart */}
        <div className="space-y-5 xl:col-span-2">
          <Card title="Add products">
            <Field label="Search by name, SKU, brand or category">
              <TextInput
                type="search"
                placeholder="Type at least 2 characters"
                value={productQuery}
                onChange={(e) => setProductQuery(e.target.value)}
                autoFocus
              />
            </Field>
            {searching && <p className="mt-2 text-xs text-slate-500">Searching...</p>}
            {productResults.length > 0 && (
              <ul className="mt-3 divide-y divide-slate-100 rounded-md border border-slate-200">
                {productResults.map((p) => (
                  <li key={p.id}>
                    <button
                      type="button"
                      className="flex w-full items-center justify-between px-3 py-2 text-left text-sm hover:bg-slate-50"
                      onClick={() => openProduct(p)}
                    >
                      <span>
                        <span className="font-medium">{p.name}</span>
                        <span className="ml-2 text-xs text-slate-500">{p.primary_sku}</span>
                      </span>
                      <span className="text-xs text-slate-500">
                        Stock {quantity(p.total_stock)} {p.unit}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}

            {activeProduct && (
              <div className="mt-4 rounded-md border border-brand-500/40 bg-brand-50 p-3">
                <div className="mb-2 flex items-center justify-between">
                  <p className="font-medium">{activeProduct.name} · choose a variant</p>
                  <button className="text-xs text-slate-600 underline" onClick={() => setActiveProduct(null)}>
                    Close
                  </button>
                </div>
                <div className="grid gap-2 md:grid-cols-2">
                  {activeProduct.variants.filter((v) => v.is_active).map((v) => {
                    const out = Number(v.current_stock) <= 0;
                    return (
                      <button
                        key={v.id}
                        type="button"
                        disabled={out}
                        onClick={() => addVariant(activeProduct, v)}
                        className="flex items-center justify-between rounded-md border border-slate-200 bg-white px-3 py-2 text-left text-sm hover:border-brand-500 disabled:opacity-50"
                      >
                        <span>
                          <span className="font-mono text-xs">{v.sku}</span>
                          <span className="ml-2">{[v.size, v.color].filter(Boolean).join(" / ") || "Standard"}</span>
                        </span>
                        <span className="text-right">
                          <span className="block font-medium">{money(v.selling_price)}</span>
                          <span className="block text-xs text-slate-500">{out ? "Out of stock" : `In stock ${quantity(v.current_stock)}`}</span>
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </Card>

          <Card title={`Bill items (${cart.length})`}>
            {cart.length === 0 ? (
              <p className="py-6 text-center text-sm text-slate-500">No items yet. Search for a product above.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-sm">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="th">Item</th>
                      <th className="th">Qty</th>
                      <th className="th">Price</th>
                      <th className="th">Discount</th>
                      <th className="th text-right">Amount</th>
                      <th className="th" />
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {totals.lines.map(({ line, total }) => (
                      <tr key={line.variant.id}>
                        <td className="td">
                          <p className="font-medium">{line.productName}</p>
                          <p className="text-xs text-slate-500">
                            {line.variant.sku} · GST {line.gstPercent}%
                          </p>
                        </td>
                        <td className="td w-24">
                          <input
                            className="input"
                            inputMode="decimal"
                            value={line.quantity}
                            onChange={(e) => updateLine(line.variant.id, { quantity: e.target.value })}
                            aria-label={`Quantity for ${line.variant.sku}`}
                          />
                        </td>
                        <td className="td w-28">
                          <input
                            className="input"
                            inputMode="decimal"
                            value={line.unitPrice}
                            onChange={(e) => updateLine(line.variant.id, { unitPrice: e.target.value })}
                            aria-label={`Price for ${line.variant.sku}`}
                          />
                        </td>
                        <td className="td w-28">
                          <input
                            className="input"
                            inputMode="decimal"
                            value={line.discount}
                            onChange={(e) => updateLine(line.variant.id, { discount: e.target.value })}
                            aria-label={`Discount for ${line.variant.sku}`}
                          />
                        </td>
                        <td className="td text-right font-medium">{money(total)}</td>
                        <td className="td">
                          <button className="text-xs text-red-700 underline" onClick={() => removeLine(line.variant.id)}>
                            Remove
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>

        {/* Right: customer, pricing, payment */}
        <div className="space-y-5">
          <Card title="Customer">
            {customer ? (
              <div className="flex items-start justify-between gap-2 text-sm">
                <div>
                  <p className="font-medium">{customer.name}</p>
                  <p className="text-xs capitalize text-slate-500">{customer.customer_type} · {customer.mobile || "no mobile"}</p>
                  <p className="text-xs text-slate-500">Currently owes {money(customer.outstanding)}</p>
                </div>
                <Button variant="secondary" onClick={() => setCustomer(null)}>Change</Button>
              </div>
            ) : (
              <>
                <p className="mb-2 text-sm text-slate-500">Walk-in customer by default. Search to sell on credit or to a named customer.</p>
                <TextInput
                  type="search"
                  placeholder="Search customer by name or mobile"
                  value={customerQuery}
                  onChange={(e) => setCustomerQuery(e.target.value)}
                />
                {customerResults.length > 0 && (
                  <ul className="mt-2 divide-y divide-slate-100 rounded-md border border-slate-200 text-sm">
                    {customerResults.map((c) => (
                      <li key={c.id}>
                        <button
                          type="button"
                          className="w-full px-3 py-2 text-left hover:bg-slate-50"
                          onClick={() => {
                            setCustomer(c);
                            setCustomerQuery("");
                            setCustomerResults([]);
                          }}
                        >
                          {c.name} <span className="text-xs text-slate-500">{c.mobile}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </>
            )}
          </Card>

          <Card title="Bill settings">
            <div className="space-y-4">
              <Field label="Prices entered are">
                <SelectInput
                  value={mode}
                  onChange={(e) => setMode(e.target.value as PricingMode)}
                  options={[
                    { value: "exclusive", label: "Before GST (GST is added)" },
                    { value: "inclusive", label: "Including GST (GST is backed out)" },
                  ]}
                />
              </Field>
            </div>
          </Card>

          <Card title="Payment">
            <div className="space-y-4">
              <Field label="Payment method">
                <SelectInput
                  value={method}
                  onChange={(e) => {
                    setMethod(e.target.value);
                    setPaidInput("");
                  }}
                  options={PAY_METHODS.filter((m) => m.value !== "credit" || customer !== null)}
                />
              </Field>
              <Field
                label="Amount received"
                hint={method === "credit" ? "Leave 0 to put the full bill on the customer's account." : `Leave blank to take the full ${money(totals.total)}.`}
              >
                <TextInput
                  inputMode="decimal"
                  placeholder={totals.total.toFixed(2)}
                  value={paidInput}
                  onChange={(e) => setPaidInput(e.target.value)}
                />
              </Field>
              {method !== "cash" && (
                <Field label="Reference (UPI ID, card last 4, cheque no.)">
                  <TextInput value={reference} onChange={(e) => setReference(e.target.value)} maxLength={100} />
                </Field>
              )}
              <Field label="Notes">
                <TextInput value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={2000} />
              </Field>
            </div>

            <dl className="mt-5 space-y-1 border-t border-slate-200 pt-4 text-sm">
              <div className="flex justify-between"><dt>Taxable value</dt><dd>{money(totals.taxable)}</dd></div>
              <div className="flex justify-between"><dt>GST</dt><dd>{money(totals.gst)}</dd></div>
              <div className="flex justify-between text-base font-semibold"><dt>Total</dt><dd>{money(totals.total)}</dd></div>
              <div className="flex justify-between"><dt>Received</dt><dd>{money(paidValue)}</dd></div>
              <div className={`flex justify-between font-medium ${dueAfterSale > 0 ? "text-amber-700" : "text-emerald-700"}`}>
                <dt>Balance due</dt><dd>{money(dueAfterSale)}</dd>
              </div>
            </dl>
            <p className="mt-2 text-xs text-slate-500">Preview only. The saved invoice is calculated by the server and is final.</p>

            <Button className="mt-4 w-full" disabled={submitting || cart.length === 0} onClick={submit}>
              {submitting ? "Saving bill..." : "Save bill"}
            </Button>
          </Card>
        </div>
      </div>
    </>
  );
}
