import { Button } from "./ui";
import { DataTable, type Column } from "./DataTable";
import { downloadCsv } from "../utils/csv";
import { money, shortDate } from "../utils/format";

export interface LedgerRow {
  date: string | null;
  type: "opening" | "bill" | "return" | "refund" | "payment";
  reference: string;
  description: string;
  debit: string;
  credit: string;
  balance: string;
}

const TYPE_LABEL: Record<LedgerRow["type"], string> = {
  opening: "Opening",
  bill: "Bill",
  return: "Return",
  refund: "Refund",
  payment: "Payment",
};

/** The statement as a table: every bill, return and payment in date order with the running balance. */
export function StatementLedger({ rows, loading }: { rows: LedgerRow[]; loading?: boolean }) {
  const columns: Column<LedgerRow>[] = [
    { key: "date", header: "Date", render: (r) => (r.date ? shortDate(r.date) : "-") },
    { key: "type", header: "Entry", render: (r) => TYPE_LABEL[r.type] },
    { key: "ref", header: "Reference", render: (r) => r.reference || "-" },
    { key: "desc", header: "Details", render: (r) => <span className="text-slate-600">{r.description}</span> },
    { key: "debit", header: "Debit (owed)", render: (r) => (Number(r.debit) > 0 ? money(r.debit) : "-"), className: "text-right" },
    { key: "credit", header: "Credit (paid)", render: (r) => (Number(r.credit) > 0 ? money(r.credit) : "-"), className: "text-right" },
    {
      key: "balance", header: "Balance",
      render: (r) => <span className="font-medium">{money(r.balance)}</span>,
      className: "text-right",
    },
  ];
  return <DataTable rows={rows} columns={columns} rowKey={(r) => `${r.type}-${r.reference}-${r.date}-${r.balance}`} loading={loading} emptyMessage="Nothing recorded yet." />;
}

/** Download the statement as a spreadsheet-friendly CSV. */
export function downloadStatement(filename: string, rows: LedgerRow[]) {
  downloadCsv(
    filename,
    ["Date", "Entry", "Reference", "Details", "Debit (owed)", "Credit (paid)", "Balance"],
    rows.map((r) => [r.date ?? "", TYPE_LABEL[r.type], r.reference, r.description, r.debit, r.credit, r.balance]),
  );
}

export function StatementActions({ onDownload }: { onDownload: () => void }) {
  return (
    <>
      <Button variant="secondary" onClick={() => window.print()}>Print</Button>
      <Button variant="secondary" onClick={onDownload}>Download CSV</Button>
    </>
  );
}
