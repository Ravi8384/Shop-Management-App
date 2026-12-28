import type { ReactNode } from "react";
import { EmptyState, Loading, Pagination } from "./ui";

export interface Column<T> {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  className?: string;
}

interface DataTableProps<T> {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  loading?: boolean;
  emptyMessage?: string;
  page?: number;
  pageSize?: number;
  total?: number;
  onPage?: (page: number) => void;
}

export function DataTable<T>({ columns, rows, rowKey, loading, emptyMessage = "No records match these filters.", page, pageSize, total, onPage }: DataTableProps<T>) {
  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      {/* Phones: each row becomes a stacked card with its labels. */}
      <div className="md:hidden">
        {rows.map((row) => (
          <div key={rowKey(row)} className="border-b border-slate-100 px-4 py-3 last:border-b-0">
            {columns.map((c) =>
              c.header ? (
                <div key={c.key} className="flex items-start justify-between gap-3 py-1 text-sm">
                  <span className="shrink-0 text-xs font-semibold uppercase tracking-wide text-slate-500">{c.header}</span>
                  <span className={`min-w-0 break-words text-right text-slate-800`}>
                    {c.render(row)}
                  </span>
                </div>
              ) : (
                <div key={c.key} className="pt-2">{c.render(row)}</div>
              ),
            )}
          </div>
        ))}
      </div>
      {/* Larger screens: the full table, scrolling sideways if it must. */}
      <div className="hidden overflow-x-auto md:block">
        <table className="min-w-full divide-y divide-slate-200">
          <thead className="bg-slate-50">
            <tr>
              {columns.map((c) => (
                <th key={c.key} className={`th ${c.className ?? ""}`}>
                  {c.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((row) => (
              <tr key={rowKey(row)} className="hover:bg-slate-50">
                {columns.map((c) => (
                  <td key={c.key} className={`td ${c.className ?? ""}`}>
                    {c.render(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {loading && <Loading />}
      {!loading && rows.length === 0 && <EmptyState message={emptyMessage} />}
      {page !== undefined && pageSize !== undefined && total !== undefined && onPage && (
        <Pagination page={page} pageSize={pageSize} total={total} onPage={onPage} />
      )}
    </div>
  );
}
