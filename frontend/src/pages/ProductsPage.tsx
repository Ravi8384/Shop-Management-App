import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useFieldArray, useForm, type SubmitHandler } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import type { Column } from "../components/DataTable";
import { Button, Card, ErrorBox, Field, Loading, PageHeader, SelectInput, TextInput } from "../components/ui";
import { ResourceListPage } from "./ResourceListPage";
import { useFetch } from "../hooks/useFetch";
import { api, errorMessage, fieldErrors } from "../services/api";
import type { Brand, Category, ProductDetail, ProductListItem } from "../types";
import { money, quantity } from "../utils/format";
import { StatusBadge } from "./ModulePages";

// ---- validation ----------------------------------------------------------------

const UNITS = ["piece", "meter", "roll", "box", "packet", "bundle"] as const;
const amount = z
  .string()
  .trim()
  .regex(/^\d+(\.\d{1,2})?$/, "Enter an amount like 120 or 120.50");
const quantityText = z.string().trim().regex(/^\d+(\.\d{1,3})?$/, "Enter a quantity like 10 or 2.5");

const variantSchema = z
  .object({
    id: z.string().optional(),
    sku: z.string().trim().min(1, "SKU is required").max(60),
    size: z.string().trim().max(60),
    color: z.string().trim().max(60),
    purchase_price: amount,
    selling_price: amount,
    mrp: amount,
    opening_stock: quantityText,
    is_active: z.boolean(),
  })
  .refine((v) => Number(v.selling_price) <= Number(v.mrp) || Number(v.mrp) === 0, {
    message: "Selling price cannot be above MRP",
    path: ["selling_price"],
  });

const productSchema = z.object({
  name: z.string().trim().min(2, "Enter at least 2 characters").max(200),
  description: z.string().max(4000),
  category_id: z.string().min(1, "Choose a category"),
  brand_id: z.string(),
  unit: z.enum(UNITS),
  gst_percent: z.string().regex(/^\d{1,2}(\.\d{1,2})?$/, "Enter a GST rate such as 18"),
  min_stock: quantityText,
  warranty_months: z.string().regex(/^\d{1,3}$/, "Enter 0 for no warranty, or the months (up to 120)")
    .refine((v) => Number(v) <= 120, "Up to 120 months"),
  is_active: z.boolean(),
  variants: z.array(variantSchema).min(1, "Add at least one variant"),
});

type ProductForm = z.infer<typeof productSchema>;

const EMPTY_VARIANT: ProductForm["variants"][number] = {
  sku: "",
  size: "",
  color: "",
  purchase_price: "0",
  selling_price: "0",
  mrp: "0",
  opening_stock: "0",
  is_active: true,
};

// ---- list ----------------------------------------------------------------------

export function ProductsPage() {
  const [params] = useSearchParams();
  const categories = useFetch<Category[]>("/categories");
  const brands = useFetch<Brand[]>("/brands");

  const columns: Column<ProductListItem>[] = [
    { key: "name", header: "Product", render: (p) => <Link className="font-medium text-brand-700 hover:underline" to={`/products/${p.id}/edit`}>{p.name}</Link> },
    { key: "category", header: "Category", render: (p) => p.category_name },
    { key: "brand", header: "Brand", render: (p) => p.brand_name ?? "-" },
    { key: "sku", header: "Primary SKU", render: (p) => `${p.primary_sku}${p.variant_count > 1 ? ` (+${p.variant_count - 1})` : ""}` },
    { key: "stock", header: "Stock", render: (p) => `${quantity(p.total_stock)} ${p.unit}`, className: "text-right" },
    { key: "price", header: "Selling price", render: (p) => money(p.selling_price), className: "text-right" },
    { key: "warranty", header: "Warranty", render: (p) => (p.warranty_months > 0 ? `${p.warranty_months} months` : "-") },
    { key: "status", header: "Stock state", render: (p) => (p.stock_status ? <StatusBadge value={p.stock_status} /> : null) },
  ];

  return (
    <ResourceListPage<ProductListItem>
      title="Products"
      description="Products with their size and colour variants. Each variant has its own SKU and stock."
      endpoint="/products"
      columns={columns}
      initialValues={params.get("q") ? { q: params.get("q") as string } : {}}
      actions={<Link to="/products/new"><Button>Add product</Button></Link>}
      filters={[
        { name: "q", label: "Search", type: "search", placeholder: "Name, SKU, brand or category" },
        { name: "category_id", label: "Category", type: "select", options: (categories.data ?? []).map((c) => ({ value: c.id, label: c.name })) },
        { name: "brand_id", label: "Brand", type: "select", options: (brands.data ?? []).map((b) => ({ value: b.id, label: b.name })) },
        { name: "stock_status", label: "Stock", type: "select", options: [
          { value: "in_stock", label: "In stock" }, { value: "low_stock", label: "Low stock" }, { value: "out_of_stock", label: "Out of stock" },
        ] },
        { name: "active", label: "Active", type: "select", options: [{ value: "true", label: "Active" }, { value: "false", label: "Inactive" }] },
        { name: "sort", label: "Sort by", type: "select", options: [
          { value: "name", label: "Name" }, { value: "price", label: "Price" }, { value: "stock", label: "Stock" },
        ] },
      ]}
    />
  );
}

// ---- create / edit -------------------------------------------------------------

export function ProductFormPage() {
  const { id } = useParams();
  const editing = Boolean(id);
  const navigate = useNavigate();
  const categories = useFetch<Category[]>("/categories");
  const brands = useFetch<Brand[]>("/brands");
  const existing = useFetch<ProductDetail>(editing ? `/products/${id}` : null);

  const [serverError, setServerError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const form = useForm<ProductForm>({
    resolver: zodResolver(productSchema),
    defaultValues: {
      name: "",
      description: "",
      category_id: "",
      brand_id: "",
      unit: "piece",
      gst_percent: "18",
      min_stock: "5",
      warranty_months: "0",
      is_active: true,
      variants: [EMPTY_VARIANT],
    },
  });
  const { register, control, handleSubmit, reset, setError, formState: { errors } } = form;
  const variants = useFieldArray({ control, name: "variants" });

  // When editing, load the product into the form once it arrives.
  useEffect(() => {
    const p = existing.data;
    if (!p) return;
    reset({
      name: p.name,
      description: p.description,
      category_id: p.category_id,
      brand_id: p.brand_id ?? "",
      unit: p.unit as ProductForm["unit"],
      gst_percent: p.gst_percent,
      min_stock: p.min_stock,
      warranty_months: String(p.warranty_months ?? 0),
      is_active: p.is_active,
      variants: p.variants.map((v) => ({
        id: v.id,
        sku: v.sku,
        size: v.size,
        color: v.color,
        purchase_price: v.purchase_price,
        selling_price: v.selling_price,
        mrp: v.mrp,
        opening_stock: "0",
        is_active: v.is_active,
      })),
    });
  }, [existing.data, reset]);

  const onSubmit: SubmitHandler<ProductForm> = async (values) => {
    setServerError(null);
    setSaving(true);
    const payload = {
      ...values,
      warranty_months: Number(values.warranty_months),
      brand_id: values.brand_id || null,
      variants: values.variants.map((v) => ({ ...v, id: v.id || undefined, size: v.size, color: v.color })),
    };
    try {
      if (editing) {
        await api.put(`/products/${id}`, payload);
      } else {
        await api.post("/products", payload);
      }
      navigate("/products");
    } catch (err) {
      const fields = fieldErrors(err);
      Object.entries(fields).forEach(([field, message]) => {
        if (field in values) setError(field as keyof ProductForm, { message });
      });
      setServerError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  if (editing && existing.loading && !existing.data) return <Loading label="Loading product..." />;
  if (existing.error) return <ErrorBox message={existing.error} />;

  return (
    <>
      <PageHeader
        title={editing ? "Edit product" : "Add product"}
        description="Variants with the same product share one name, category and GST. Opening stock is only applied when a variant is created."
        actions={<Link to="/products"><Button variant="secondary">Back to products</Button></Link>}
      />
      <ErrorBox message={serverError} />
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-5">
        <Card title="Product details">
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            <Field label="Name *" error={errors.name?.message}>
              <TextInput {...register("name")} />
            </Field>
            <Field label="Category *" error={errors.category_id?.message}>
              <SelectInput {...register("category_id")} placeholder="Choose a category" options={(categories.data ?? []).map((c) => ({ value: c.id, label: c.name }))} />
            </Field>
            <Field label="Brand" error={errors.brand_id?.message}>
              <SelectInput {...register("brand_id")} placeholder="No brand" options={(brands.data ?? []).map((b) => ({ value: b.id, label: b.name }))} />
            </Field>
            <Field label="Unit *" error={errors.unit?.message}>
              <SelectInput {...register("unit")} options={UNITS.map((u) => ({ value: u, label: u }))} />
            </Field>
            <Field label="GST %" error={errors.gst_percent?.message}>
              <TextInput inputMode="decimal" {...register("gst_percent")} />
            </Field>
            <Field label="Minimum stock (alert level)" error={errors.min_stock?.message}>
              <TextInput inputMode="decimal" {...register("min_stock")} />
            </Field>
            <Field label="Warranty (months, 0 = none)" error={errors.warranty_months?.message}>
              <TextInput inputMode="numeric" {...register("warranty_months")} />
            </Field>
            <Field label="Description" error={errors.description?.message}>
              <TextInput {...register("description")} />
            </Field>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="h-4 w-4" {...register("is_active")} /> Active (available for sale)
            </label>
          </div>
        </Card>

        <Card
          title={`Variants (${variants.fields.length})`}
          actions={
            <Button variant="secondary" onClick={() => variants.append({ ...EMPTY_VARIANT })}>
              Add variant
            </Button>
          }
        >
          {errors.variants?.message && <p className="mb-3 text-sm text-red-600">{errors.variants.message}</p>}
          <div className="space-y-4">
            {variants.fields.map((field, index) => {
              const rowErrors = errors.variants?.[index];
              return (
                <div key={field.id} className="rounded-lg border border-slate-200 p-3">
                  <div className="grid gap-3 md:grid-cols-4 xl:grid-cols-8">
                    <Field label="SKU *" error={rowErrors?.sku?.message}>
                      <TextInput {...register(`variants.${index}.sku`)} />
                    </Field>
                    <Field label="Size" error={rowErrors?.size?.message}>
                      <TextInput {...register(`variants.${index}.size`)} />
                    </Field>
                    <Field label="Colour" error={rowErrors?.color?.message}>
                      <TextInput {...register(`variants.${index}.color`)} />
                    </Field>
                    <Field label="Purchase price" error={rowErrors?.purchase_price?.message}>
                      <TextInput inputMode="decimal" {...register(`variants.${index}.purchase_price`)} />
                    </Field>
                    <Field label="Selling price *" error={rowErrors?.selling_price?.message}>
                      <TextInput inputMode="decimal" {...register(`variants.${index}.selling_price`)} />
                    </Field>
                    <Field label="MRP" error={rowErrors?.mrp?.message}>
                      <TextInput inputMode="decimal" {...register(`variants.${index}.mrp`)} />
                    </Field>
                    {editing ? (
                      <div className="text-xs text-slate-500">
                        <p className="label">Stock</p>
                        <p className="py-2 text-sm text-slate-700">Change stock with purchases or adjustments.</p>
                      </div>
                    ) : (
                      <Field label="Opening stock" error={rowErrors?.opening_stock?.message}>
                        <TextInput inputMode="decimal" {...register(`variants.${index}.opening_stock`)} />
                      </Field>
                    )}
                    <div className="flex items-end justify-between gap-2">
                      <label className="flex items-center gap-2 text-sm">
                        <input type="checkbox" className="h-4 w-4" {...register(`variants.${index}.is_active`)} /> Active
                      </label>
                      <Button variant="ghost" disabled={variants.fields.length === 1} onClick={() => variants.remove(index)}>
                        Remove
                      </Button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </Card>

        <div className="flex justify-end gap-2">
          <Link to="/products"><Button variant="secondary">Cancel</Button></Link>
          <Button type="submit" disabled={saving}>
            {saving ? "Saving..." : editing ? "Save changes" : "Create product"}
          </Button>
        </div>
      </form>
    </>
  );
}
