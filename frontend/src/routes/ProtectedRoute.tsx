import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import type { Role } from "../types";
import { Loading } from "../components/ui";

/** Sends visitors without a session to the login page. Optionally restricts by role. */
export function ProtectedRoute({ roles }: { roles?: Role[] }) {
  const { user, ready, hasRole } = useAuth();
  const location = useLocation();

  if (!ready) return <Loading label="Checking your session..." />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (roles && !hasRole(...roles)) {
    return (
      <div className="rounded-xl border border-amber-200 bg-amber-50 p-6 text-sm text-amber-800">
        Your role does not have access to this page. Ask an administrator if you need it.
      </div>
    );
  }
  return <Outlet />;
}
