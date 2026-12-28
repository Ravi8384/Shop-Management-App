import { Link, useParams } from "react-router-dom";
import { StatementActions, StatementLedger, downloadStatement, type LedgerRow } from "../components/StatementLedger";
import { Button, Card, ErrorBox, Loading, PageHeader, StatTile } from "../components/ui";
import { useFetch } from "../hooks/useFetch";
import { fileSlug } from "../utils/csv";
import { money, shortDate } from "../utils/format";

interface SupplierStatement {
  supplier: { id: string; name: string; phone: string; gstin: string; credit_days: number; outstanding: string };
  summary: { opening_due: string; billed: string; paid: string; advance_held: string; balance: string };
  ledger: LedgerRow[];
  ledger_balance: string;
}

/** Statement of account for a supplier: every bill, return and payment with dates and the running balance. */
export function SupplierStatementPage() {
  const { id } = useParams();
  const { data, error, loading } = useFetch<SupplierStatement>(id ? `/suppliers/${id}/statement` : null);

  if (loading && !data) return <Loading label="Loading statement..." />;
  if (error) return <><ErrorBox message={error} /><Link className="text-sm text-brand-700 underline" to="/suppliers">Back to suppliers</Link></>;
  if (!data) return null;

  const { supplier, summary } = data;
  const owes = Number(summary.balance) > 0;
  const download = () => downloadStatement(`supplier-statement-${fileSlug(supplier.name)}-${new Date().toISOString().slice(0, 10)}.csv`, data.ledger);

  return (
    <>
      <PageHeader
        title={`Statement · ${supplier.name}`}
        description={`Credit period ${supplier.credit_days} days${supplier.gstin ? ` · GSTIN ${supplier.gstin}` : ""}. Every bill, return and payment in date order.`}
        actions={
          <>
            <Link to={`/suppliers/${supplier.id}`}><Button variant="secondary">Back to supplier</Button></Link>
            <StatementActions onDownload={download} />
          </>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile label="Billed" value={money(summary.billed)} hint="Received bills, after returns" />
        <StatTile label="Paid" value={money(summary.paid)} tone="green" hint="All payments to this supplier" />
        <StatTile
          label={owes ? "We owe" : "Settled"}
          value={money(summary.balance)}
          tone={owes ? "amber" : "green"}
          hint={Number(summary.advance_held) > 0 ? `Advance with supplier: ${money(summary.advance_held)}` : undefined}
        />
        <StatTile label="Opening balance" value={money(summary.opening_due)} hint="Owed before this system (still unpaid)" />
      </div>

      <Card title="Statement" className="mt-5">
        <StatementLedger rows={data.ledger} />
        <p className="mt-3 text-xs text-slate-500">
          Debit is what the shop owes the supplier (bills); credit is what has been paid or returned. The balance after the
          last line ({money(data.ledger_balance)}, as of {shortDate(new Date().toISOString().slice(0, 10))}) is the amount owed.
        </p>
      </Card>
    </>
  );
}
