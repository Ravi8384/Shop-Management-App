import type { FormConfig, Values } from "./ResourceFormPage";
import { money } from "../utils/format";

const PAY_METHODS = [
  { value: "cash", label: "Cash" },
  { value: "upi", label: "UPI" },
  { value: "card", label: "Card" },
  { value: "bank_transfer", label: "Bank transfer" },
];

const today = () => new Date().toISOString().slice(0, 10);
const thisMonth = () => new Date().toISOString().slice(0, 7);

export const customerForm: FormConfig = {
  title: "Customer",
  description: "Retail and wholesale customers. Credit sales are added to the customer balance.",
  listPath: "/customers",
  createUrl: "/customers",
  updateUrl: (id) => `/customers/${id}`,
  loadUrl: (id) => `/customers/${id}`,
  fields: [
    { name: "name", label: "Name", kind: "text", required: true, maxLength: 200 },
    {
      name: "customer_type", label: "Customer type", kind: "select", required: true, default: "retail",
      options: [
        { value: "retail", label: "Retail" },
        { value: "wholesale", label: "Wholesale" },
        { value: "electrician", label: "Electrician" },
        { value: "contractor", label: "Contractor" },
      ],
    },
    { name: "mobile", label: "Mobile", kind: "text", maxLength: 30 },
    { name: "email", label: "Email", kind: "email", maxLength: 255 },
    { name: "gstin", label: "GSTIN", kind: "text", maxLength: 15 },
    { name: "opening_balance", label: "Opening balance", kind: "money", default: "0", hint: "Amount they owed before using this system." },
    { name: "address", label: "Address", kind: "textarea" },
    { name: "is_active", label: "Active", kind: "checkbox", default: true },
  ],
};

export const supplierForm: FormConfig = {
  title: "Supplier",
  listPath: "/suppliers",
  createUrl: "/suppliers",
  updateUrl: (id) => `/suppliers/${id}`,
  loadUrl: (id) => `/suppliers/${id}`,
  fields: [
    { name: "name", label: "Supplier name", kind: "text", required: true, minLength: 2, maxLength: 200 },
    { name: "contact_person", label: "Contact person", kind: "text", maxLength: 120 },
    { name: "phone", label: "Phone", kind: "text", maxLength: 30 },
    { name: "email", label: "Email", kind: "email", maxLength: 255 },
    { name: "gstin", label: "GSTIN", kind: "text", maxLength: 15 },
    { name: "payment_terms", label: "Payment terms", kind: "text", maxLength: 120, hint: "Written terms, for example: pay on delivery or cheque" },
    { name: "credit_days", label: "Credit period (days)", kind: "number", required: true, default: "30", hint: "Each bill from this supplier is due this many days after the bill date." },
    { name: "opening_balance", label: "Opening balance", kind: "money", default: "0", hint: "Amount we owed this supplier before using this system." },
    { name: "address", label: "Address", kind: "textarea" },
    { name: "is_active", label: "Active", kind: "checkbox", default: true },
  ],
};

export const employeeForm: FormConfig = {
  title: "Employee",
  description: "Staff records. Salary and attendance are managed from the Staff page.",
  listPath: "/staff",
  createUrl: "/employees",
  updateUrl: (id) => `/employees/${id}`,
  loadUrl: (id) => `/employees/${id}`,
  fields: [
    { name: "name", label: "Full name", kind: "text", required: true, minLength: 2, maxLength: 120 },
    { name: "designation", label: "Designation", kind: "text", maxLength: 80, hint: "For example: Electrician, Helper, Cashier" },
    { name: "mobile", label: "Mobile", kind: "text", maxLength: 30 },
    { name: "email", label: "Email", kind: "email", maxLength: 255 },
    { name: "joining_date", label: "Joining date", kind: "date", required: true, default: today },
    { name: "monthly_salary", label: "Monthly salary", kind: "money", default: "0" },
    {
      name: "status", label: "Status", kind: "select", required: true, default: "active",
      options: [
        { value: "active", label: "Active" },
        { value: "inactive", label: "Inactive" },
      ],
    },
    { name: "address", label: "Address", kind: "textarea" },
  ],
};

export const salaryForm: FormConfig = {
  title: "Pay salary",
  description: "Record a salary payment. The amount cannot exceed what is still pending for that month.",
  listPath: "/staff",
  createUrl: "/salary/payments",
  fields: [
    { name: "employee_id", label: "Employee", kind: "select", required: true, optionsFrom: "/employees?status=active&page_size=100", optionsKey: "items" },
    { name: "salary_month", label: "Salary month", kind: "month", required: true, default: thisMonth },
    { name: "amount", label: "Amount", kind: "money", required: true },
    { name: "payment_date", label: "Payment date", kind: "date", required: true, default: today },
    {
      name: "payment_method", label: "Paid by", kind: "select", required: true, default: "cash",
      options: PAY_METHODS,
    },
    { name: "notes", label: "Notes", kind: "textarea" },
  ],
};

export const expenseForm: FormConfig = {
  title: "Add expense",
  description: "Shop expenses such as rent, electricity and transport.",
  listPath: "/expenses",
  createUrl: "/expenses",
  fields: [
    { name: "category_id", label: "Category", kind: "select", required: true, optionsFrom: "/expenses/categories" },
    { name: "description", label: "Description", kind: "text", required: true, minLength: 2, maxLength: 255 },
    { name: "amount", label: "Amount", kind: "money", required: true },
    { name: "expense_date", label: "Date", kind: "date", required: true, default: today },
    { name: "payment_method", label: "Paid by", kind: "select", required: true, default: "cash", options: PAY_METHODS },
  ],
  toPayload: (v) => ({
    category_id: Number(v.category_id),
    description: String(v.description).trim(),
    amount: String(v.amount).trim(),
    expense_date: v.expense_date,
    payment_method: v.payment_method,
  }),
};

export const paymentForm: FormConfig = {
  title: "Record payment",
  editTitle: "Edit payment",
  description: "Money received from a customer, or paid to a supplier. It is applied to the oldest open bills first.",
  listPath: "/payments",
  createUrl: "/payments",
  updateUrl: (id) => `/payments/${id}`,
  loadUrl: (id) => `/payments/${id}`,
  fields: [
    {
      name: "party_type", label: "Paid by or to", kind: "select", required: true, default: "customer", createOnly: true,
      options: [
        { value: "customer", label: "Customer (money received)" },
        { value: "supplier", label: "Supplier (money paid)" },
      ],
    },
    { name: "customer_id", label: "Customer", kind: "select", required: true, createOnly: true, showIf: { field: "party_type", equals: "customer" }, optionsFrom: "/customers?page_size=100", optionsKey: "items" },
    {
      name: "supplier_id", label: "Supplier", kind: "select", required: true, createOnly: true,
      showIf: { field: "party_type", equals: "supplier" }, optionsFrom: "/suppliers?page_size=100", optionsKey: "items",
      hint: "Choosing a supplier shows only that supplier's bills below.",
    },
    {
      name: "purchase_id", label: "Bill to pay", kind: "select", nullable: true,
      showIf: { field: "party_type", equals: "supplier" },
      optionsFrom: (v) => (v.supplier_id ? `/purchases?supplier_id=${v.supplier_id}&due=open&page_size=100` : null),
      optionsKey: "items",
      optionLabelFn: (p) => `${p.purchase_number} · ${money(String(p.outstanding_amount))} still due`,
      hint: "Leave empty to pay the supplier's oldest open bills first.",
    },
    { name: "amount", label: "Amount", kind: "money", required: true },
    { name: "payment_date", label: "Date", kind: "date", required: true, default: today },
    { name: "method", label: "Method", kind: "select", required: true, default: "cash", options: PAY_METHODS },
    { name: "reference_number", label: "Reference", kind: "text", maxLength: 100, hint: "UPI ID, cheque number or card last 4 digits" },
    { name: "allow_advance", label: "Keep extra as advance", kind: "checkbox", default: false },
    { name: "notes", label: "Notes", kind: "textarea" },
  ],
  toPayload: (v, ctx) => {
    const isCustomer = v.party_type === "customer";
    const purchaseId = isCustomer ? null : String(v.purchase_id ?? "") || null;
    const common = {
      amount: String(v.amount).trim(),
      payment_date: v.payment_date,
      method: v.method,
      reference_number: String(v.reference_number ?? "").trim(),
      notes: String(v.notes ?? "").trim(),
      purchase_id: purchaseId,
    };
    if (ctx.editing) {
      // The customer or supplier of a recorded payment cannot be changed.
      return { ...common, allow_advance: Boolean(v.allow_advance) };
    }
    return {
      ...common,
      party_type: v.party_type,
      customer_id: isCustomer ? v.customer_id : null,
      supplier_id: isCustomer ? null : v.supplier_id,
      allow_advance: Boolean(v.allow_advance),
      client_request_id: ctx.requestId,
    };
  },
};

export const warrantyForm: FormConfig = {
  title: "New warranty",
  description: "Warranties are created automatically when a product with a warranty period is sold. Use this form only for older sales that were not recorded in this system.",
  listPath: "/warranty",
  createUrl: "/warranties",
  fields: [
    { name: "variant_id", label: "Product (SKU)", kind: "variant", required: true },
    { name: "customer_id", label: "Customer", kind: "select", nullable: true, optionsFrom: "/customers?page_size=100", optionsKey: "items" },
    { name: "purchase_date", label: "Purchase date", kind: "date", required: true, default: today },
    { name: "duration_months", label: "Warranty (months)", kind: "number", required: true, default: "12" },
    { name: "serial_number", label: "Serial number", kind: "text", maxLength: 100 },
  ],
  toPayload: (v) => ({
    variant_id: v.variant_id,
    customer_id: v.customer_id || null,
    purchase_date: v.purchase_date,
    duration_months: Number(v.duration_months),
    serial_number: String(v.serial_number ?? "").trim(),
  }),
};

export const adjustmentForm: FormConfig = {
  title: "Adjust stock",
  description: "Correct stock after a count or when goods are damaged. Every change is logged with the reason.",
  listPath: "/inventory",
  createUrl: "/inventory/adjustments",
  fields: [
    { name: "variant_id", label: "Product (SKU)", kind: "variant", required: true },
    {
      name: "adjustment_type", label: "Type", kind: "select", required: true, default: "increase",
      options: [
        { value: "increase", label: "Increase (found extra stock)" },
        { value: "decrease", label: "Decrease (count was lower)" },
        { value: "damaged", label: "Damaged (remove from stock)" },
      ],
    },
    { name: "quantity", label: "Quantity", kind: "qty", required: true },
    { name: "reason", label: "Reason", kind: "text", required: true, minLength: 3, maxLength: 500, hint: "For example: stock count on 28 Dec" },
  ],
  toPayload: (v) => ({
    variant_id: v.variant_id,
    adjustment_type: v.adjustment_type,
    quantity: String(v.quantity).trim(),
    reason: String(v.reason).trim(),
  }),
};

export const userForm: FormConfig = {
  title: "User",
  description: "Staff who sign in to the shop system. Roles decide what each person can see and change.",
  listPath: "/users",
  createUrl: "/users",
  updateUrl: (id) => `/users/${id}`,
  loadUrl: () => "/users?page_size=100",
  loadPick: (data, id) => (data as { items: Record<string, unknown>[] }).items.find((u) => u.id === id),
  fields: [
    { name: "name", label: "Full name", kind: "text", required: true, minLength: 2, maxLength: 120 },
    { name: "email", label: "Email (login)", kind: "email", required: true, createOnly: true, maxLength: 255 },
    { name: "role", label: "Role", kind: "select", required: true, default: "cashier", options: [
      { value: "admin", label: "Admin" }, { value: "manager", label: "Manager" }, { value: "cashier", label: "Cashier" },
    ] },
    { name: "password", label: "Password", kind: "password", required: true, hint: "At least 8 characters. Leave blank when editing to keep the current password.", maxLength: 128 },
    { name: "is_active", label: "Can sign in", kind: "checkbox", default: true, editOnly: true },
  ],
  toPayload: (v, ctx) => {
    const payload: Record<string, unknown> = { name: String(v.name).trim(), role: v.role };
    if (!ctx.editing) payload.email = String(v.email).trim().toLowerCase();
    if (String(v.password ?? "") !== "") payload.password = v.password;
    if (ctx.editing) payload.is_active = Boolean(v.is_active);
    return payload;
  },
};

export const categoryForm: FormConfig = {
  title: "Category",
  listPath: "/catalog",
  createUrl: "/categories",
  updateUrl: (id) => `/categories/${id}`,
  loadUrl: () => "/categories",
  loadPick: (data, id) => (data as Record<string, unknown>[]).find((c) => c.id === id),
  fields: [
    { name: "name", label: "Name", kind: "text", required: true, maxLength: 120 },
    { name: "description", label: "Description", kind: "textarea" },
    { name: "is_active", label: "Active", kind: "checkbox", default: true },
  ],
};

export const brandForm: FormConfig = {
  title: "Brand",
  listPath: "/catalog",
  createUrl: "/brands",
  updateUrl: (id) => `/brands/${id}`,
  loadUrl: () => "/brands",
  loadPick: (data, id) => (data as Record<string, unknown>[]).find((b) => b.id === id),
  fields: [
    { name: "name", label: "Name", kind: "text", required: true, maxLength: 120 },
    { name: "is_active", label: "Active", kind: "checkbox", default: true },
  ],
};

export const settingsForm: FormConfig = {
  title: "Shop settings",
  description: "Shown on invoices and used as defaults when adding products.",
  listPath: "/",
  singleton: { url: "/settings" },
  fields: [
    { name: "shop_name", label: "Shop name", kind: "text", required: true, minLength: 2, maxLength: 200 },
    { name: "owner_name", label: "Owner name", kind: "text", maxLength: 120 },
    { name: "phone", label: "Phone", kind: "text", maxLength: 30 },
    { name: "email", label: "Email", kind: "email", maxLength: 255 },
    { name: "gstin", label: "GSTIN", kind: "text", maxLength: 15 },
    { name: "logo_url", label: "Logo URL", kind: "text", maxLength: 500 },
    { name: "invoice_prefix", label: "Invoice prefix", kind: "text", required: true, maxLength: 10 },
    { name: "purchase_prefix", label: "Purchase prefix", kind: "text", required: true, maxLength: 10 },
    { name: "default_gst_percent", label: "Default GST %", kind: "money", required: true },
    { name: "default_min_stock", label: "Default minimum stock", kind: "qty", required: true },
    { name: "credit_days", label: "Credit days", kind: "number", required: true, hint: "Bills unpaid after this many days show as overdue." },
    {
      name: "default_unit", label: "Default unit", kind: "select", required: true,
      options: ["piece", "meter", "roll", "box", "packet", "bundle"].map((u) => ({ value: u, label: u })),
    },
    {
      name: "default_pricing_mode", label: "Default pricing", kind: "select", required: true,
      options: [
        { value: "exclusive", label: "Before GST" },
        { value: "inclusive", label: "Including GST" },
      ],
    },
    { name: "address", label: "Address", kind: "textarea" },
    { name: "invoice_footer", label: "Invoice footer", kind: "text", maxLength: 500 },
    { name: "terms_and_conditions", label: "Terms and conditions", kind: "textarea" },
  ],
  toPayload: (v) => {
    const out: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(v as Values)) {
      out[key] = typeof value === "string" ? value.trim() : value;
    }
    out.credit_days = Number(v.credit_days);
    return out;
  },
};
