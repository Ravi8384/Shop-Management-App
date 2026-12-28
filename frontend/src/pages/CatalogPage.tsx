import { Link } from "react-router-dom";
import { Button, Badge, PageHeader } from "../components/ui";
import { DataTable, type Column } from "../components/DataTable";
import { useFetch } from "../hooks/useFetch";

interface CategoryRow {
  id: string;
  name: string;
  description: string;
  is_active: boolean;
  product_count: number;
}

interface BrandRow {
  id: string;
  name: string;
  is_active: boolean;
}

/** Categories and brands must exist before products can be added. */
export function CatalogPage() {
  const categories = useFetch<CategoryRow[]>("/categories");
  const brands = useFetch<BrandRow[]>("/brands");

  const categoryColumns: Column<CategoryRow>[] = [
    { key: "name", header: "Category", render: (c) => <Link className="text-brand-700 hover:underline" to={`/categories/${c.id}/edit`}>{c.name}</Link> },
    { key: "products", header: "Products", render: (c) => c.product_count, className: "text-right" },
    { key: "active", header: "Status", render: (c) => <Badge tone={c.is_active ? "green" : "slate"}>{c.is_active ? "Active" : "Inactive"}</Badge> },
  ];
  const brandColumns: Column<BrandRow>[] = [
    { key: "name", header: "Brand", render: (b) => <Link className="text-brand-700 hover:underline" to={`/brands/${b.id}/edit`}>{b.name}</Link> },
    { key: "active", header: "Status", render: (b) => <Badge tone={b.is_active ? "green" : "slate"}>{b.is_active ? "Active" : "Inactive"}</Badge> },
  ];

  return (
    <>
      <PageHeader title="Categories & brands" description="Used to group and filter products." />
      <div className="grid gap-5 xl:grid-cols-2">
        <section>
          <div className="mb-2 flex justify-between">
            <h2 className="font-semibold">Categories</h2>
            <Link to="/categories/new"><Button>Add category</Button></Link>
          </div>
          <DataTable rows={categories.data ?? []} columns={categoryColumns} rowKey={(c) => c.id} loading={categories.loading} emptyMessage="No categories yet." />
        </section>
        <section>
          <div className="mb-2 flex justify-between">
            <h2 className="font-semibold">Brands</h2>
            <Link to="/brands/new"><Button>Add brand</Button></Link>
          </div>
          <DataTable rows={brands.data ?? []} columns={brandColumns} rowKey={(b) => b.id} loading={brands.loading} emptyMessage="No brands yet." />
        </section>
      </div>
    </>
  );
}
