import { useEffect, useRef, useState, type FormEvent } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { api } from "../services/api";
import type { Role } from "../types";

interface NavItem {
  to: string;
  label: string;
  roles?: Role[];
}

const NAV: NavItem[] = [
  { to: "/", label: "Dashboard" },
  { to: "/sales", label: "Sales & Billing" },
  { to: "/customers", label: "Customers" },
  { to: "/payments", label: "Payments & Credit" },
  { to: "/products", label: "Products" },
  { to: "/inventory", label: "Inventory", roles: ["admin", "manager"] },
  { to: "/suppliers", label: "Suppliers", roles: ["admin", "manager"] },
  { to: "/purchases", label: "Purchases", roles: ["admin", "manager"] },
  { to: "/expenses", label: "Expenses", roles: ["admin", "manager"] },
  { to: "/staff", label: "Staff & Salary", roles: ["admin", "manager"] },
  { to: "/warranty", label: "Warranty" },
  { to: "/catalog", label: "Categories & brands", roles: ["admin", "manager"] },
  { to: "/reports", label: "Reports", roles: ["admin", "manager"] },
  { to: "/users", label: "Users", roles: ["admin"] },
  { to: "/settings", label: "Shop Settings", roles: ["admin"] },
];

export function AppLayout() {
  const { user, hasRole, logout } = useAuth();
  const navigate = useNavigate();
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("sidebar") === "collapsed");
  const [menuOpen, setMenuOpen] = useState(false);
  // On phones the sidebar is a drawer that opens from the menu button. Desktop keeps the fixed sidebar.
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [lowStock, setLowStock] = useState(0);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    localStorage.setItem("sidebar", collapsed ? "collapsed" : "expanded");
  }, [collapsed]);

  // Low-stock badge: the count is refreshed when the layout mounts.
  useEffect(() => {
    if (!hasRole("admin", "manager")) return;
    api
      .get<unknown[]>("/inventory/low-stock")
      .then((r) => setLowStock(r.data.length))
      .catch(() => setLowStock(0));
  }, [hasRole]);

  useEffect(() => {
    function close(event: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) setMenuOpen(false);
    }
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  function onSearch(event: FormEvent) {
    event.preventDefault();
    if (search.trim()) navigate(`/products?q=${encodeURIComponent(search.trim())}`);
  }

  async function onLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  const items = NAV.filter((item) => !item.roles || hasRole(...item.roles));

  return (
    <div className="flex min-h-screen">
      {drawerOpen && <div className="fixed inset-0 z-40 bg-slate-900/50 md:hidden" onClick={() => setDrawerOpen(false)} aria-hidden="true" />}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-60 flex-col overflow-y-auto bg-slate-900 text-slate-100 transition-transform md:sticky md:top-0 md:z-auto md:h-screen md:shrink-0 md:self-start md:translate-x-0 md:transition-all ${
          drawerOpen ? "translate-x-0" : "-translate-x-full"
        } ${collapsed ? "md:w-16" : "md:w-60"}`}
      >
        <div className="flex items-center justify-between px-4 py-4">
          <span className={`font-semibold ${collapsed ? "md:hidden" : ""}`}>Electrical Shop</span>
          <button
            className="rounded p-1 text-slate-300 hover:bg-slate-800 md:hidden"
            onClick={() => setDrawerOpen(false)}
            aria-label="Close menu"
          >
            ✕
          </button>
          <button
            className="hidden rounded p-1 text-slate-300 hover:bg-slate-800 md:block"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? "»" : "«"}
          </button>
        </div>
        <nav className="flex-1 space-y-1 px-2 pb-4">
          {items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              title={item.label}
              onClick={() => setDrawerOpen(false)}
              className={({ isActive }) =>
                `flex items-center justify-between rounded-md px-3 py-2 text-sm ${isActive ? "bg-brand-600 text-white" : "text-slate-300 hover:bg-slate-800"}`
              }
            >
              <span className={collapsed ? "md:sr-only" : ""}>{item.label}</span>
              {item.to === "/inventory" && lowStock > 0 && (
                <span className={`rounded-full bg-red-500 px-2 text-xs text-white ${collapsed ? "md:hidden" : ""}`}>{lowStock}</span>
              )}
            </NavLink>
          ))}
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-slate-200 bg-white px-3 py-3 md:justify-between md:gap-4 md:px-5">
          <button
            className="shrink-0 rounded-md p-2 text-slate-700 hover:bg-slate-100 md:hidden"
            onClick={() => setDrawerOpen(true)}
            aria-label="Open menu"
          >
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <path d="M3 6h18M3 12h18M3 18h18" />
            </svg>
          </button>
          <form onSubmit={onSearch} className="min-w-0 flex-1 md:max-w-md md:flex-none md:w-full">
            <input
              className="input"
              type="search"
              placeholder="Search products by name, SKU, brand or category"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              aria-label="Global product search"
            />
          </form>
          <div className="relative" ref={menuRef}>
            <button className="flex items-center gap-2 rounded-md px-2 py-1 hover:bg-slate-100" onClick={() => setMenuOpen((o) => !o)} aria-expanded={menuOpen}>
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-500 text-sm font-semibold text-white">
                {user?.name.charAt(0).toUpperCase()}
              </span>
              <span className="hidden text-sm sm:block">
                <span className="block font-medium">{user?.name}</span>
                <span className="block text-xs capitalize text-slate-500">{user?.role}</span>
              </span>
            </button>
            {menuOpen && (
              <div className="absolute right-0 z-40 mt-2 w-48 rounded-md border border-slate-200 bg-white py-1 shadow-lg">
                <button className="block w-full px-4 py-2 text-left text-sm text-red-700 hover:bg-slate-50" onClick={onLogout}>
                  Log out
                </button>
              </div>
            )}
          </div>
        </header>
        <main className="flex-1 p-3 md:p-5">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
