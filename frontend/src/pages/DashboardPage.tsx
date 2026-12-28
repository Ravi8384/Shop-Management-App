import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useAuth } from "../contexts/AuthContext";
import { useFetch } from "../hooks/useFetch";
import { Card, ErrorBox, Loading, PageHeader, StatTile } from "../components/ui";
import { money, shortDate } from "../utils/format";
import type { DashboardSummary } from "../types";

const COLORS = ["#d97706", "#0284c7", "#16a34a", "#9333ea", "#dc2626", "#0d9488", "#ca8a04", "#64748b"];

export function DashboardPage() {
  const { hasRole } = useAuth();
  const isAdmin = hasRole("admin");
  const { data, error, loading } = useFetch<DashboardSummary>("/dashboard/summary");

  if (loading && !data) return <Loading label="Loading dashboard..." />;
  if (error) return <ErrorBox message={error} />;
  if (!data) return null;

  return (
    <>
      <PageHeader title="Dashboard" description="Today's position at a glance." />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile label="Today's sales" value={money(data.today_sales)} />
        <StatTile label="This month's sales" value={money(data.monthly_sales)} />
        <StatTile label="Customers owe" value={money(data.customer_outstanding)} tone="amber" hint="Includes opening dues" />
        <StatTile label="Low / out of stock" value={String(data.low_stock_products)} tone={data.low_stock_products > 0 ? "red" : "green"} hint="Products at or below minimum" />
        {isAdmin && (
          <>
            <StatTile label="Estimated gross profit (month)" value={money(data.estimated_gross_profit_month)} tone="green" hint="Before expenses and salaries" />
            <StatTile label="Monthly expenses" value={money(data.monthly_expenses)} />
            <StatTile label="We owe suppliers" value={money(data.supplier_outstanding)} />
          </>
        )}
        <StatTile label="Active products" value={String(data.total_products)} hint={`${data.total_customers} customers · ${data.total_suppliers} suppliers`} />
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-3">
        <Card title="Daily sales (last 30 days)" className="xl:col-span-2">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.daily_sales.map((d) => ({ ...d, total: Number(d.total) }))}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tickFormatter={(v: string) => shortDate(v)} fontSize={11} />
                <YAxis fontSize={11} />
                <Tooltip formatter={(v: number) => money(v)} />
                <Line type="monotone" dataKey="total" stroke="#d97706" strokeWidth={2} dot={false} name="Sales" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card title="Top products (last 30 days)">
          {data.top_products.length === 0 ? (
            <p className="text-sm text-slate-500">No sales yet.</p>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={data.top_products.map((p) => ({ name: p.product, value: Number(p.quantity) }))} dataKey="value" nameKey="name" outerRadius={90}>
                    {data.top_products.map((_, i) => (
                      <Cell key={i} fill={COLORS[i % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                  <Legend fontSize={11} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      {isAdmin && (
        <Card title="Monthly sales (last 12 months)" className="mt-5">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.monthly_sales_trend.map((m) => ({ ...m, total: Number(m.total) }))}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="month" fontSize={11} />
                <YAxis fontSize={11} />
                <Tooltip formatter={(v: number) => money(v)} />
                <Bar dataKey="total" fill="#0284c7" name="Sales" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}

      <div className="mt-5 grid gap-5 xl:grid-cols-2">
        <Card title="Recent sales" actions={<Link className="text-sm text-brand-700 hover:underline" to="/sales">View all</Link>}>
          <ul className="divide-y divide-slate-100 text-sm">
            {data.recent_sales.map((s) => (
              <li key={s.id} className="flex justify-between py-2">
                <span>
                  {s.invoice_number} · {s.customer_name}
                </span>
                <span className="font-medium">{money(s.grand_total)}</span>
              </li>
            ))}
            {data.recent_sales.length === 0 && <li className="py-2 text-slate-500">No sales yet.</li>}
          </ul>
        </Card>
        <Card title="Payments pending from customers" actions={<Link className="text-sm text-brand-700 hover:underline" to="/payments">Record payment</Link>}>
          <ul className="divide-y divide-slate-100 text-sm">
            {data.pending_customer_payments.map((s) => (
              <li key={s.id} className="flex justify-between py-2">
                <span>
                  {s.invoice_number} · {s.customer_name}
                </span>
                <span className="font-medium text-amber-700">{money(s.outstanding)}</span>
              </li>
            ))}
            {data.pending_customer_payments.length === 0 && <li className="py-2 text-slate-500">Nothing outstanding.</li>}
          </ul>
        </Card>
      </div>
    </>
  );
}
