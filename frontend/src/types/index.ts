// Shapes returned by the FastAPI backend. Money and quantities arrive as strings to avoid float errors.

export type Role = "admin" | "manager" | "cashier";

export interface User {
  id: string;
  name: string;
  email: string;
  role: Role;
  is_active: boolean;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Option {
  value: string;
  label: string;
}

export interface Category {
  id: string;
  name: string;
  description: string;
  is_active: boolean;
  product_count: number;
}

export interface Brand {
  id: string;
  name: string;
  is_active: boolean;
}

export interface ProductListItem {
  id: string;
  name: string;
  category_name: string;
  brand_name: string | null;
  unit: string;
  gst_percent: string;
  min_stock: string;
  warranty_months: number;
  is_active: boolean;
  total_stock: string;
  primary_sku: string;
  selling_price: string;
  variant_count: number;
  stock_status?: "in_stock" | "low_stock" | "out_of_stock";
}

export interface Variant {
  id: string;
  sku: string;
  size: string;
  color: string;
  purchase_price: string;
  selling_price: string;
  mrp: string;
  current_stock: string;
  is_active: boolean;
}

export interface ProductDetail {
  id: string;
  name: string;
  description: string;
  category_id: string;
  category_name: string;
  brand_id: string | null;
  brand_name: string | null;
  unit: string;
  gst_percent: string;
  min_stock: string;
  warranty_months: number;
  is_active: boolean;
  total_stock: string;
  variants: Variant[];
}

export interface DashboardSummary {
  today_sales: string;
  monthly_sales: string;
  total_products: number;
  total_customers: number;
  total_suppliers: number;
  low_stock_products: number;
  customer_outstanding: string;
  supplier_outstanding: string;
  monthly_expenses: string;
  estimated_gross_profit_month: string;
  daily_sales: { date: string; total: string }[];
  monthly_sales_trend: { month: string; total: string }[];
  top_products: { product: string; quantity: string }[];
  recent_sales: {
    id: string;
    invoice_number: string;
    sale_date: string;
    customer_name: string;
    grand_total: string;
    outstanding: string;
  }[];
  pending_customer_payments: {
    id: string;
    invoice_number: string;
    customer_name: string;
    outstanding: string;
    sale_date: string;
  }[];
}

export interface Supplier {
  id: string;
  name: string;
  contact_person: string;
  phone: string;
  email: string;
  gstin: string;
  opening_balance: string;
  payment_terms: string;
  /** Days allowed to pay each bill after its bill date. */
  credit_days: number;
  is_active: boolean;
  outstanding: string;
}

export interface SupplierBill {
  id: string;
  purchase_number: string;
  supplier_invoice_no: string;
  purchase_date: string;
  due_date: string | null;
  status: string;
  total_amount: string;
  paid_amount: string;
  outstanding_amount: string;
  payment_status: string;
  bill_state: "paid" | "overdue" | "due_soon" | "open";
  /** Days past due (positive) or days left (negative). Null when paid or no due date. */
  days: number | null;
}

export interface SupplierBills {
  items: SupplierBill[];
  total: number;
  page: number;
  page_size: number;
  today: string;
  summary: { billed: string; paid: string; balance: string; overdue: string };
}

export interface WarrantyRow {
  /** Group id: the invoice line's id, or the warranty's own id for a warranty registered by hand. */
  id: string;
  customer_id: string | null;
  customer_name: string;
  product_name: string;
  category_name: string;
  sku: string;
  purchase_date: string;
  expiry_date: string;
  duration_months: number;
  serial_number: string;
  /** Units in this group (one invoice line can carry several). */
  quantity: number;
  /** Units in this group that were returned or cancelled. */
  returned_quantity: number;
  /** A single number, or "first to last" when the group has several units. */
  warranty_number: string;
  /** The shared claim status of the units, or "mixed" when they differ. */
  status: string;
}

export interface SupplierWarrantyReceipt {
  id: string;
  quantity: string;
  received_date: string;
  notes: string;
}

export interface SupplierWarrantyReturn {
  id: string;
  return_number: string;
  variant_id: string;
  sku: string;
  product_name: string;
  quantity: string;
  received_quantity: string;
  still_with_supplier: string;
  sent_date: string;
  status: "with_supplier" | "partly_received" | "received";
  reason: string;
  notes: string;
  receipts: SupplierWarrantyReceipt[];
}

