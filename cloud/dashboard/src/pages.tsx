import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api, formatMoney, isSafeRedirect } from "./api";
import { useAuth } from "./auth";
import { useAsync } from "./hooks";
import { ErrorNote, Loading, PageHead, StatusPill } from "./ui";

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : "Something went wrong.";
}

// The customer login endpoint is a later milestone; for now the dashboard
// accepts a bearer token minted by the backend so the authed pages can be used.
export function LoginPage() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [value, setValue] = useState("");
  const from = (location.state as { from?: string } | null)?.from ?? "/";

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (value.trim()) {
      signIn(value.trim());
      navigate(from, { replace: true });
    }
  }

  return (
    <div className="auth-wrap">
      <form className="card auth-card" onSubmit={handleSubmit}>
        <div className="brand" style={{ padding: 0, marginBottom: "1rem" }}>
          <span className="mark">Z</span>
          <b>ZipAgent</b>
        </div>
        <h1>Sign in</h1>
        <p className="sub">Paste your access token to open your dashboard.</p>
        <div className="field">
          <label htmlFor="token">Access token</label>
          <input
            id="token"
            type="password"
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder="eyJ..."
            autoComplete="off"
            required
          />
        </div>
        <button type="submit" className="btn primary" style={{ width: "100%" }}>
          Continue
        </button>
        <p className="muted" style={{ marginTop: "1rem", fontSize: "0.85rem" }}>
          Administrator? <Link to="/admin/login">Sign in with MFA</Link>
        </p>
      </form>
    </div>
  );
}

export function OverviewPage() {
  const sub = useAsync(() => api.subscription(), []);
  const devices = useAsync(() => api.devices(), []);
  const activeDevices = devices.data?.filter((d) => d.status === "active").length;
  return (
    <>
      <PageHead eyebrow="Dashboard" title="Overview" sub="Your plan, devices and status at a glance." />
      <div className="grid cols-3">
        <div className="card stat">
          <span className="label">Plan</span>
          <span className="value accent">{sub.data?.plan_id ?? "-"}</span>
        </div>
        <div className="card stat">
          <span className="label">Status</span>
          <span className="value">{sub.data ? <StatusPill status={sub.data.status} /> : "-"}</span>
        </div>
        <div className="card stat">
          <span className="label">Active devices</span>
          <span className="value">{activeDevices ?? "-"}</span>
        </div>
      </div>
      {sub.data?.reauth_required && (
        <div className="notice warn" role="alert" style={{ marginTop: "1rem" }}>
          Your UPI mandate needs re-authorization. Open Subscription to continue.
        </div>
      )}
      {sub.error && <ErrorNote error={sub.error} />}
      {devices.error && <ErrorNote error={devices.error} />}
    </>
  );
}

export function SubscriptionPage() {
  const sub = useAsync(() => api.subscription(), []);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function handleReauthorize() {
    if (!sub.data) return;
    setBusy(true);
    setErr(null);
    try {
      const res = await api.reauthorize(sub.data.id);
      if (res.checkout_url && isSafeRedirect(res.checkout_url)) {
        window.location.assign(res.checkout_url);
      } else {
        setErr("Could not start re-authorization. Please try again later.");
      }
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHead eyebrow="Billing" title="Subscription" sub="Your current plan and payment method." />
      {sub.loading && <Loading />}
      {sub.error && <ErrorNote error={sub.error} />}
      {sub.data && (
        <div className="card">
          <div className="grid cols-2">
            <div className="stat">
              <span className="label">Plan</span>
              <span className="value accent">{sub.data.plan_id}</span>
            </div>
            <div className="stat">
              <span className="label">Status</span>
              <span className="value">
                <StatusPill status={sub.data.status} />
              </span>
            </div>
            <div className="stat">
              <span className="label">Billing</span>
              <span className="value" style={{ fontSize: "1.1rem" }}>
                {sub.data.billing_cycle ?? "-"} / {sub.data.billing_currency ?? "-"}
              </span>
            </div>
            <div className="stat">
              <span className="label">Payment method</span>
              <span className="value" style={{ fontSize: "1.1rem" }}>
                {sub.data.payment_method ?? "-"}
              </span>
            </div>
          </div>
          {sub.data.reauth_required && (
            <>
              <div className="notice warn" role="alert" style={{ marginTop: "1rem" }}>
                Your UPI Autopay mandate needs re-authorization before the next renewal.
              </div>
              {err && (
                <div className="notice err" role="alert">
                  {err}
                </div>
              )}
              <button type="button" className="btn primary" disabled={busy} onClick={handleReauthorize}>
                {busy ? "Starting..." : "Re-authorize UPI mandate"}
              </button>
            </>
          )}
        </div>
      )}
    </>
  );
}

export function BillingPage() {
  const payments = useAsync(() => api.billing(), []);
  return (
    <>
      <PageHead eyebrow="Billing" title="Billing history" sub="Your past payments. No card data is stored." />
      {payments.loading && <Loading />}
      {payments.error && <ErrorNote error={payments.error} />}
      {payments.data && (
        <div className="card" style={{ padding: 0, overflow: "hidden" }}>
          <table>
            <caption className="muted" style={{ padding: "0.6rem 0.8rem", textAlign: "left" }}>
              Payment history
            </caption>
            <thead>
              <tr>
                <th scope="col">Date</th>
                <th scope="col">Status</th>
                <th scope="col">Amount</th>
                <th scope="col">Tax</th>
              </tr>
            </thead>
            <tbody>
              {payments.data.length === 0 && (
                <tr>
                  <td colSpan={4} className="muted">
                    No payments yet.
                  </td>
                </tr>
              )}
              {payments.data.map((p) => (
                <tr key={p.id}>
                  <td>{p.occurred_at ? new Date(p.occurred_at).toLocaleDateString() : "-"}</td>
                  <td>
                    <StatusPill status={p.status} />
                  </td>
                  <td>{formatMoney(p.amount_minor, p.currency)}</td>
                  <td>{formatMoney(p.tax_minor, p.currency)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

export function DevicesPage() {
  const devices = useAsync(() => api.devices(), []);
  return (
    <>
      <PageHead eyebrow="Account" title="Devices" sub="Machines activated against your license." />
      {devices.loading && <Loading />}
      {devices.error && <ErrorNote error={devices.error} />}
      {devices.data && (
        <div className="card" style={{ padding: 0, overflow: "hidden" }}>
          <table>
            <caption className="muted" style={{ padding: "0.6rem 0.8rem", textAlign: "left" }}>
              Activated devices
            </caption>
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Platform</th>
                <th scope="col">Install id</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {devices.data.length === 0 && (
                <tr>
                  <td colSpan={4} className="muted">
                    No devices activated.
                  </td>
                </tr>
              )}
              {devices.data.map((d) => (
                <tr key={d.id}>
                  <td style={{ color: "var(--text)" }}>{d.name ?? "Unnamed"}</td>
                  <td>{d.platform ?? "-"}</td>
                  <td className="muted">{d.install_id.slice(0, 12)}…</td>
                  <td>
                    <StatusPill status={d.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

export function AccountPage() {
  const account = useAsync(() => api.account(), []);
  return (
    <>
      <PageHead eyebrow="Account" title="Account" sub="Your profile and security." />
      {account.loading && <Loading />}
      {account.error && <ErrorNote error={account.error} />}
      {account.data && (
        <div className="card grid cols-2">
          <div className="stat">
            <span className="label">Email</span>
            <span className="value" style={{ fontSize: "1.1rem" }}>
              {account.data.email}
            </span>
          </div>
          <div className="stat">
            <span className="label">Role</span>
            <span className="value" style={{ fontSize: "1.1rem" }}>
              {account.data.role}
            </span>
          </div>
          <div className="stat">
            <span className="label">Two-factor</span>
            <span className="value" style={{ fontSize: "1.1rem" }}>
              {account.data.mfa_enabled ? "Enabled" : "Not enabled"}
            </span>
          </div>
          <div className="stat">
            <span className="label">Billing account</span>
            <span className="value" style={{ fontSize: "1.1rem" }}>
              {account.data.has_paddle_customer ? "Linked" : "None"}
            </span>
          </div>
        </div>
      )}
    </>
  );
}
