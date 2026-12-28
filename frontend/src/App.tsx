import { Link, Route, Routes } from "react-router-dom";
import { AppLayout } from "./layouts/AppLayout";
import { ProtectedRoute } from "./routes/ProtectedRoute";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { ProductFormPage, ProductsPage } from "./pages/ProductsPage";
import { SalesPOSPage } from "./pages/SalesPOSPage";
import { SaleDetailPage } from "./pages/SaleDetailPage";
import { CustomerStatementPage } from "./pages/CustomerStatementPage";
import { SupplierStatementPage } from "./pages/SupplierStatementPage";
import { PurchaseDetailPage } from "./pages/PurchaseDetailPage";
import { PurchaseFormPage } from "./pages/PurchaseFormPage";
import { SupplierBillsPage } from "./pages/SupplierBillsPage";
import { AttendancePage } from "./pages/StaffPages";
import { CatalogPage } from "./pages/CatalogPage";
import { ResourceFormPage } from "./pages/ResourceFormPage";
import {
  adjustmentForm, brandForm, categoryForm, customerForm, employeeForm, expenseForm,
  paymentForm, salaryForm, settingsForm, supplierForm, userForm, warrantyForm,
} from "./pages/formConfigs";
import {
  CustomersPage, EmployeesPage, ExpensesPage, InventoryPage, PaymentsPage, PurchasesPage,
  ReportsPage, SalesPage, SuppliersPage, UsersPage, WarrantyPage,
} from "./pages/ModulePages";

function NotFoundPage() {
  return (
    <div className="py-16 text-center">
      <h1 className="text-lg font-semibold">Page not found</h1>
      <Link className="mt-3 inline-block text-brand-700 underline" to="/">Back to dashboard</Link>
    </div>
  );
}

const MANAGE = ["admin", "manager"] as const;

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />}>
          <Route index element={<DashboardPage />} />

          {/* Everyone */}
          <Route path="sales" element={<SalesPage />} />
          <Route path="sales/new" element={<SalesPOSPage />} />
          <Route path="sales/:id" element={<SaleDetailPage />} />
          <Route path="customers" element={<CustomersPage />} />
          <Route path="customers/new" element={<ResourceFormPage config={customerForm} />} />
          <Route path="customers/:id" element={<CustomerStatementPage />} />
          <Route path="customers/:id/edit" element={<ResourceFormPage config={customerForm} />} />
          <Route path="payments" element={<PaymentsPage />} />
          <Route path="payments/new" element={<ResourceFormPage config={paymentForm} />} />
          <Route path="payments/:id/edit" element={<ResourceFormPage config={paymentForm} />} />
          <Route path="products" element={<ProductsPage />} />
          <Route path="products/new" element={<ProductFormPage />} />
          <Route path="products/:id/edit" element={<ProductFormPage />} />
          <Route path="warranty" element={<WarrantyPage />} />
          <Route path="warranty/new" element={<ResourceFormPage config={warrantyForm} />} />

          {/* Administrators and managers */}
          <Route element={<ProtectedRoute roles={[...MANAGE]} />}>
            <Route path="inventory" element={<InventoryPage />} />
            <Route path="inventory/adjust" element={<ResourceFormPage config={adjustmentForm} />} />
            <Route path="suppliers" element={<SuppliersPage />} />
            <Route path="suppliers/new" element={<ResourceFormPage config={supplierForm} />} />
            <Route path="suppliers/:id" element={<SupplierBillsPage />} />
            <Route path="suppliers/:id/statement" element={<SupplierStatementPage />} />
            <Route path="suppliers/:id/edit" element={<ResourceFormPage config={supplierForm} />} />
            <Route path="purchases" element={<PurchasesPage />} />
            <Route path="purchases/new" element={<PurchaseFormPage />} />
            <Route path="purchases/:id" element={<PurchaseDetailPage />} />
            <Route path="expenses" element={<ExpensesPage />} />
            <Route path="expenses/new" element={<ResourceFormPage config={expenseForm} />} />
            <Route path="staff" element={<EmployeesPage />} />
            <Route path="staff/new" element={<ResourceFormPage config={employeeForm} />} />
            <Route path="staff/:id/edit" element={<ResourceFormPage config={employeeForm} />} />
            <Route path="staff/salary/new" element={<ResourceFormPage config={salaryForm} />} />
            <Route path="staff/attendance" element={<AttendancePage />} />
            <Route path="catalog" element={<CatalogPage />} />
            <Route path="categories/new" element={<ResourceFormPage config={categoryForm} />} />
            <Route path="categories/:id/edit" element={<ResourceFormPage config={categoryForm} />} />
            <Route path="brands/new" element={<ResourceFormPage config={brandForm} />} />
            <Route path="brands/:id/edit" element={<ResourceFormPage config={brandForm} />} />
            <Route path="reports" element={<ReportsPage />} />
          </Route>

          {/* Administrators only */}
          <Route element={<ProtectedRoute roles={["admin"]} />}>
            <Route path="users" element={<UsersPage />} />
            <Route path="users/new" element={<ResourceFormPage config={userForm} />} />
            <Route path="users/:id/edit" element={<ResourceFormPage config={userForm} />} />
            <Route path="settings" element={<ResourceFormPage config={settingsForm} />} />
          </Route>

          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Route>
    </Routes>
  );
}
