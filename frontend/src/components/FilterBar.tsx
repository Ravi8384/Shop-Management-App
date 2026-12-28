import type { ReactNode } from "react";
import { Button } from "./ui";

export type FilterDef =
  | { name: string; label: string; type: "search"; placeholder?: string }
  | { name: string; label: string; type: "select"; options: { value: string; label: string }[] }
  | { name: string; label: string; type: "date" };

interface FilterBarProps {
  filters: FilterDef[];
  values: Record<string, string>;
  onChange: (name: string, value: string) => void;
  onReset: () => void;
  extra?: ReactNode;
}

/** Filter controls shared by all list pages. Empty values are not sent to the API. */
export function FilterBar({ filters, values, onChange, onReset, extra }: FilterBarProps) {
  return (
    <div className="mb-4 flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
      {filters.map((f) => (
        <div key={f.name} className={f.type === "search" ? "min-w-[220px] flex-1" : "min-w-[150px]"}>
          <label className="mb-1 block text-xs font-medium text-slate-500" htmlFor={`filter-${f.name}`}>
            {f.label}
          </label>
          {f.type === "select" ? (
            <select id={`filter-${f.name}`} className="input" value={values[f.name] ?? ""} onChange={(e) => onChange(f.name, e.target.value)}>
              <option value="">All</option>
              {f.options.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          ) : (
            <input
              id={`filter-${f.name}`}
              className="input"
              type={f.type === "date" ? "date" : "search"}
              placeholder={f.type === "search" ? f.placeholder ?? "Search..." : undefined}
              value={values[f.name] ?? ""}
              onChange={(e) => onChange(f.name, e.target.value)}
            />
          )}
        </div>
      ))}
      {extra}
      <Button variant="secondary" onClick={onReset}>
        Clear filters
      </Button>
    </div>
  );
}
