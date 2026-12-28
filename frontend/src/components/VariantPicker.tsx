import { useEffect, useState } from "react";
import { api, errorMessage } from "../services/api";
import type { Page, ProductDetail, ProductListItem, Variant } from "../types";
import { money, quantity } from "../utils/format";
import { Button, ErrorBox, TextInput } from "./ui";

export interface PickedVariant {
  variantId: string;
  label: string;
  product: ProductDetail;
  variant: Variant;
}

interface VariantPickerProps {
  onPick: (picked: PickedVariant) => void;
  selectedLabel?: string;
  onClear?: () => void;
}

/** Search a product, then choose one of its variants (SKU). Used wherever a specific SKU is needed. */
export function VariantPicker({ onPick, selectedLabel, onClear }: VariantPickerProps) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<ProductListItem[]>([]);
  const [product, setProduct] = useState<ProductDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const term = query.trim();
    if (term.length < 2) {
      setResults([]);
      return;
    }
    const timer = setTimeout(() => {
      api
        .get<Page<ProductListItem>>("/products", { params: { q: term, page_size: 10, active: true } })
        .then((r) => setResults(r.data.items))
        .catch((e) => setError(errorMessage(e)));
    }, 250);
    return () => clearTimeout(timer);
  }, [query]);

  async function open(item: ProductListItem) {
    setError(null);
    try {
      const { data } = await api.get<ProductDetail>(`/products/${item.id}`);
      setProduct(data);
      setResults([]);
      setQuery("");
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  return (
    <div className="space-y-2">
      {selectedLabel && (
        <div className="flex items-center justify-between rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
          <span>Selected: {selectedLabel}</span>
          {onClear && (
            <button type="button" className="text-xs underline" onClick={onClear}>
              Change
            </button>
          )}
        </div>
      )}
      <ErrorBox message={error} />
      <TextInput
        type="search"
        placeholder="Search product by name, SKU, brand (min 2 letters)"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
      {results.length > 0 && (
        <ul className="divide-y divide-slate-100 rounded-md border border-slate-200 text-sm">
          {results.map((p) => (
            <li key={p.id}>
              <button type="button" className="flex w-full justify-between px-3 py-2 text-left hover:bg-slate-50" onClick={() => open(p)}>
                <span>
                  {p.name} <span className="text-xs text-slate-500">{p.primary_sku}</span>
                </span>
                <span className="text-xs text-slate-500">Stock {quantity(p.total_stock)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {product && (
        <div className="rounded-md border border-brand-500/40 bg-brand-50 p-3">
          <div className="mb-2 flex items-center justify-between text-sm">
            <span className="font-medium">{product.name}: pick a variant</span>
            <button type="button" className="text-xs underline" onClick={() => setProduct(null)}>
              Close
            </button>
          </div>
          <div className="grid gap-2 md:grid-cols-2">
            {product.variants
              .filter((v) => v.is_active)
              .map((v) => (
                <Button
                  key={v.id}
                  variant="secondary"
                  className="justify-between text-left"
                  onClick={() => {
                    onPick({ variantId: v.id, label: `${product.name} · ${v.sku}`, product, variant: v });
                    setProduct(null);
                  }}
                >
                  <span className="font-mono text-xs">{v.sku}</span>
                  <span className="text-xs">
                    {[v.size, v.color].filter(Boolean).join(" / ") || "Standard"} · {money(v.selling_price)} · stock {quantity(v.current_stock)}
                  </span>
                </Button>
              ))}
          </div>
        </div>
      )}
    </div>
  );
}
