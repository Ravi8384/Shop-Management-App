import { useState, type FormEvent } from "react";
import { DataTable, type Column } from "../components/DataTable";
import { Badge, Button, Card, ErrorBox, Field, Modal, TextInput } from "../components/ui";
import { VariantPicker } from "../components/VariantPicker";
import { useFetch } from "../hooks/useFetch";
import { api, errorMessage } from "../services/api";
import type { SupplierWarrantyReturn } from "../types";
import { quantity, shortDate } from "../utils/format";

const QTY_RE = /^\d+(\.\d{1,3})?$/;
const todayIso = () => new Date().toISOString().slice(0, 10);

function statusBadge(status: SupplierWarrantyReturn["status"]) {
  if (status === "received") return <Badge tone="green">All back</Badge>;
  if (status === "partly_received") return <Badge tone="blue">Partly back</Badge>;
  return <Badge tone="amber">With supplier</Badge>;
}

/**
 * Warranty items left with a supplier. Sending them takes them out of stock; when the supplier
 * sends them back (all or part), the stock is added again and the record is updated.
 */
export function SupplierWarrantyPanel({ supplierId }: { supplierId: string }) {
  const list = useFetch<{ items: SupplierWarrantyReturn[] }>(`/suppliers/${supplierId}/warranty-returns`);

  const [sendOpen, setSendOpen] = useState(false);
  const [sendVariant, setSendVariant] = useState<{ id: string; label: string } | null>(null);
  const [sendQty, setSendQty] = useState("");
  const [sendDate, setSendDate] = useState(todayIso());
  const [sendReason, setSendReason] = useState("");

  const [receiving, setReceiving] = useState<SupplierWarrantyReturn | null>(null);
  const [receiveQty, setReceiveQty] = useState("");
  const [receiveDate, setReceiveDate] = useState(todayIso());

  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  function closeSend() {
    setSendOpen(false);
    setFormError(null);
  }

  function closeReceive() {
    setReceiving(null);
    setFormError(null);
  }

  function openReceive(row: SupplierWarrantyReturn) {
    setReceiving(row);
    setReceiveQty(row.still_with_supplier);
    setReceiveDate(todayIso());
    setFormError(null);
  }

  async function submitSend(e: FormEvent) {
    e.preventDefault();
    setFormError(null);
    if (!sendVariant) return setFormError("Choose the product first.");
    if (!QTY_RE.test(sendQty.trim()) || Number(sendQty) <= 0) return setFormError("Enter a quantity such as 2 or 2.5.");
    setSaving(true);
    try {
      await api.post(`/suppliers/${supplierId}/warranty-returns`, {
        variant_id: sendVariant.id, quantity: sendQty.trim(), sent_date: sendDate, reason: sendReason.trim(), notes: "",
      });
      setSendVariant(null);
      setSendQty("");
      setSendReason("");
      closeSend();
      list.refetch();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function submitReceive(e: FormEvent) {
    e.preventDefault();
    if (!receiving) return;
    setFormError(null);
    if (!QTY_RE.test(receiveQty.trim()) || Number(receiveQty) <= 0) return setFormError("Enter a quantity such as 1 or 2.5.");
    if (Number(receiveQty) > Number(receiving.still_with_supplier)) {
      return setFormError(`Only ${quantity(receiving.still_with_supplier)} is still with the supplier.`);
    }
    setSaving(true);
    try {
      await api.post(`/suppliers/${supplierId}/warranty-returns/${receiving.id}/receive`, {
        quantity: receiveQty.trim(), received_date: receiveDate, notes: "",
      });
      closeReceive();
      list.refetch();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  const rows = list.data?.items ?? [];
  const stillOut = rows.reduce((sum, r) => sum + Number(r.still_with_supplier), 0);

  const columns: Column<SupplierWarrantyReturn>[] = [
    { key: "no", header: "Return no.", render: (r) => r.return_number },
    { key: "product", header: "Product (SKU)", render: (r) => <span>{r.product_name} <span className="text-slate-500">· {r.sku}</span></span> },
    { key: "sent", header: "Sent on", render: (r) => shortDate(r.sent_date) },
    { key: "qty", header: "Sent", render: (r) => quantity(r.quantity), className: "text-right" },
    { key: "back", header: "Back with us", render: (r) => quantity(r.received_quantity), className: "text-right" },
    {
      key: "out", header: "Still with supplier",
      render: (r) => <span className={Number(r.still_with_supplier) > 0 ? "font-medium text-amber-700" : ""}>{quantity(r.still_with_supplier)}</span>,
      className: "text-right",
    },
    { key: "status", header: "Status", render: (r) => statusBadge(r.status) },
    { key: "reason", header: "Reason", render: (r) => r.reason || "-" },
    {
      key: "action", header: "",
      render: (r) =>
        Number(r.still_with_supplier) > 0 ? (
          <Button variant="secondary" onClick={() => openReceive(r)}>Receive back</Button>
        ) : null,
    },
  ];

  return (
    <Card
      title={`Warranty items with this supplier${rows.length ? ` (${quantity(stillOut)} units out)` : ""}`}
      actions={<Button onClick={() => { setFormError(null); setSendOpen(true); }}>Send items to supplier</Button>}
    >
      <p className="mb-3 text-xs text-slate-500">
        Items sent here are taken out of stock and stay with the supplier until they are sent back. Receiving them back adds them to stock again. No money moves on this list.
      </p>
      <ErrorBox message={list.error} />
      <DataTable
        rows={rows}
        columns={columns}
        rowKey={(r) => r.id}
        loading={list.loading && !list.data}
        emptyMessage="No warranty items are with this supplier."
      />

      <Modal
        open={sendOpen}
        title="Send warranty items to supplier"
        onClose={closeSend}
        footer={
          <>
            <Button variant="secondary" onClick={closeSend}>Cancel</Button>
            <Button type="submit" form="send-warranty-form" disabled={saving}>{saving ? "Saving..." : "Send"}</Button>
          </>
        }
      >
        <form id="send-warranty-form" onSubmit={submitSend} className="space-y-3">
          <ErrorBox message={formError} />
          <Field label="Product (SKU) *">
            <VariantPicker
              selectedLabel={sendVariant?.label}
              onClear={() => setSendVariant(null)}
              onPick={({ variantId, label }) => setSendVariant({ id: variantId, label })}
            />
          </Field>
          <Field label="Quantity *" hint="Taken out of stock now">
            <TextInput inputMode="decimal" value={sendQty} onChange={(e) => setSendQty(e.target.value)} />
          </Field>
          <Field label="Date sent *">
            <TextInput type="date" value={sendDate} onChange={(e) => setSendDate(e.target.value)} />
          </Field>
          <Field label="Reason" hint="For example: faulty on arrival, failed under warranty">
            <TextInput maxLength={500} value={sendReason} onChange={(e) => setSendReason(e.target.value)} />
          </Field>
        </form>
      </Modal>

      <Modal
        open={receiving !== null}
        title={`Receive back${receiving ? ` · ${receiving.sku}` : ""}`}
        onClose={closeReceive}
        footer={
          <>
            <Button variant="secondary" onClick={closeReceive}>Cancel</Button>
            <Button type="submit" form="receive-warranty-form" disabled={saving}>{saving ? "Saving..." : "Add to stock"}</Button>
          </>
        }
      >
        <form id="receive-warranty-form" onSubmit={submitReceive} className="space-y-3">
          <ErrorBox message={formError} />
          <p>
            Still with the supplier: <strong>{receiving ? quantity(receiving.still_with_supplier) : "-"}</strong>. You can receive all of it or part of it now.
          </p>
          <Field label="Quantity received *">
            <TextInput inputMode="decimal" value={receiveQty} onChange={(e) => setReceiveQty(e.target.value)} />
          </Field>
          <Field label="Date received *">
            <TextInput type="date" value={receiveDate} onChange={(e) => setReceiveDate(e.target.value)} />
          </Field>
        </form>
      </Modal>
    </Card>
  );
}
