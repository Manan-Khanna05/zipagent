import { NavLink, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "./auth";
import {
  AccountPage,
  BillingPage,
  DevicesPage,
  LoginPage,
  OverviewPage,
  SubscriptionPage,
} from "./pages";
import { AdminDashboardPage, AdminLoginPage } from "./admin";

function navClass({ isActive }: { isActive: boolean }): string {
  return isActive ? "active" : "";
}

function Sidebar() {
  const { signOut } = useAuth();
  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="mark">Z</span>
        <b>ZipAgent</b>
      </div>
      <nav className="nav" aria-label="Dashboard">
        <NavLink to="/" end className={navClass}>
          Overview
        </NavLink>
        <NavLink to="/subscription" className={navClass}>
          Subscription
        </NavLink>
        <NavLink to="/billing" className={navClass}>
          Billing
        </NavLink>
        <NavLink to="/devices" className={navClass}>
          Devices
        </NavLink>
        <NavLink to="/account" className={navClass}>
          Account
        </NavLink>
        <div className="sep" />
        <NavLink to="/admin" className={navClass}>
          Admin
        </NavLink>
      </nav>
      <button type="button" className="btn" style={{ marginTop: "auto" }} onClick={signOut}>
        Sign out
      </button>
    </aside>
  );
}

function Shell() {
  return (
    <div className="shell">
      <Sidebar />
      <main className="main">
        <Outlet />
      </main>
    </div>
  );
}

// Gate a set of routes behind a token, redirecting to the appropriate login
// (customer vs admin) and remembering where the user was headed.
function ProtectedLayout({ loginPath }: { loginPath: string }) {
  const { token } = useAuth();
  const location = useLocation();
  if (!token) return <Navigate to={loginPath} replace state={{ from: location.pathname }} />;
  return <Shell />;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/admin/login" element={<AdminLoginPage />} />
      <Route element={<ProtectedLayout loginPath="/login" />}>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/subscription" element={<SubscriptionPage />} />
        <Route path="/billing" element={<BillingPage />} />
        <Route path="/devices" element={<DevicesPage />} />
        <Route path="/account" element={<AccountPage />} />
      </Route>
      <Route element={<ProtectedLayout loginPath="/admin/login" />}>
        <Route path="/admin" element={<AdminDashboardPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
