import { useMemo, useState, type ReactNode } from "react";
import { DataTable, type Column } from "../components/DataTable";
import { FilterBar, type FilterDef } from "../components/FilterBar";
import { ErrorBox, PageHeader } from "../components/ui";
import { useFetch } from "../hooks/useFetch";
import type { Page } from "../types";

interface ResourceListPageProps<T> {
  title: string;
  description?: string;
  endpoint: string;
  /** Either the columns, or a function that receives a refresh callback (for row actions). */
  columns: Column<T>[] | ((refresh: () => void) => Column<T>[]);
  filters?: FilterDef[];
  actions?: ReactNode;
  pageSize?: number;
  emptyMessage?: string;
  initialValues?: Record<string, string>;
  rowKey?: (row: T) => string;
}

/**
 * A paginated, filterable table backed by a list endpoint that returns { items, total, page, page_size }.
 * Used by the list screens of most modules.
 */
export function ResourceListPage<T>({
  title,
  description,
  endpoint,
  columns,
  filters = [],
  actions,
  pageSize = 25,
  emptyMessage,
  initialValues,
  rowKey,
}: ResourceListPageProps<T>) {
  const [values, setValues] = useState<Record<string, string>>(initialValues ?? {});
  const [page, setPage] = useState(1);

  const params = useMemo(() => {
    const out: Record<string, string | number> = { page, page_size: pageSize };
    for (const [key, value] of Object.entries(values)) {
      if (value.trim() !== "") out[key] = value.trim();
    }
    return out;
  }, [values, page, pageSize]);

  const { data, error, loading, refetch } = useFetch<Page<T>>(endpoint, params);
  const resolvedColumns = typeof columns === "function" ? columns(refetch) : columns;

  function change(name: string, value: string) {
    setValues((prev) => ({ ...prev, [name]: value }));
    setPage(1);
  }

  return (
    <>
      <PageHeader title={title} description={description} actions={actions} />
      {filters.length > 0 && <FilterBar filters={filters} values={values} onChange={change} onReset={() => { setValues({}); setPage(1); }} />}
      <ErrorBox message={error} />
      <DataTable
        columns={resolvedColumns}
        rows={data?.items ?? []}
        rowKey={rowKey ?? ((row) => String((row as { id?: unknown }).id ?? ""))}
        loading={loading}
        emptyMessage={emptyMessage}
        page={page}
        pageSize={pageSize}
        total={data?.total ?? 0}
        onPage={setPage}
      />
    </>
  );
}
