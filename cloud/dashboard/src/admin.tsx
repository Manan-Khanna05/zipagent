import { useState } from "react";
import type { FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ApiError, api, formatMoney } from "./api";
import type { AdminSub } from "./api";
import { useAuth } from "./auth";
import { useAsync } from "./hooks";
import { ErrorNote, Loading, StatusPill } from "./ui";

const STATUSES = ["free", "trialing", "active", "past_due", "paused", "canceled", "expired"];
const DESTRUCTIVE = new Set(["canceled", "expired"]);

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : "Something went wrong.";
}

export function AdminLoginPage() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const from = (location.state as { from?: string } | null)?.from ?? "/admin";

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const res = await api.adminLogin(email, password, code);
      signIn(res.access_token);
      navigate(from, { replace: true });
    } catch (e2) {
      setErr(errorMessage(e2));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-wrap">
      <form className="card auth-card" onSubmit={handleSubmit}>
        <div className="brand" style={{ padding: 0, marginBottom: "1rem" }}>
          <span className="mark">Z</span>
          <b>ZipAgent Admin</b>
        </div>
        <h1>Admin sign in</h1>
        <p className="sub">Password and an authenticator code are required.</p>
        {err && (
          <div className="notice err" role="alert">
            {err}
          </div>
        )}
        <div className="field">
          <label htmlFor="email">Email</label>
          <input
            id="email"
            type="email"
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </div>
        <div className="field">
          <label htmlFor="code">Authenticator code</label>
          <input
            id="code"
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]{6}"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="123456"
            required
          />
        </div>
        <button type="submit" className="btn primary" style={{ width: "100%" }} disabled={busy}>
          {busy ? "Verifying..." : "Sign in"}
        </button>
      </form>
    </div>
  );
}

function MoneyRow({ label, byCurrency }: { label: string; byCurrency: Record<string, number> }) {
  const entries = Object.entries(byCurrency);
  return (
    <div className="card stat">
      <span className="label">{label}</span>
      <span className="value accent" style={{ fontSize: "1.4rem" }}>
        {entries.length === 0
          ? "-"
          : entries.map(([cur, amt]) => formatMoney(amt, cur)).join("  ·  ")}
      </span>
    </div>
  );
}

function isAuthError(err: Error | null): boolean {
  return err instanceof ApiError && (err.status === 401 || err.status === 403);
}

export function AdminDashboardPage() {
  const metrics = useAsync(() => api.adminMetrics(), []);
  const health = useAsync(() => api.adminWebhookHealth(), []);
  const [reload, setReload] = useState(0);
  const subs = useAsync(() => api.adminSubs(), [reload]);
  const [err, setErr] = useState<string | null>(null);
  const [pendingId, setPendingId] = useState<string | null>(null);

  async function handleCorrect(sub: AdminSub, status: string) {
    if (status === sub.status) return;
    if (DESTRUCTIVE.has(status)) {
      const ok = window.confirm(`Set ${sub.plan_id} subscription to "${status}"? This is audit-logged.`);
      if (!ok) {
        // Nudge the controlled <select> back to the real value.
        setReload((n) => n + 1);
        return;
      }
    }
    setErr(null);
    setPendingId(sub.id);
    try {
      await api.adminCorrect(sub.id, status);
      setReload((n) => n + 1);
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPendingId(null);
    }
  }

  // Backend returns 401/403 when the session is not an admin MFA session.
  const unauthorized = isAuthError(metrics.error) || isAuthError(subs.error);

  return (
    <>
      <header className="page-head">
        <div className="eyebrow">Operations</div>
        <h1>Admin</h1>
        <p>Revenue, webhook health and manual entitlement correction. Every change is audit-logged.</p>
      </header>

      {unauthorized && (
        <div className="notice warn" role="alert">
          This view needs an admin MFA session. Sign in at <code>/admin/login</code>.
        </div>
      )}
      {err && (
        <div className="notice err" role="alert">
          {err}
        </div>
      )}
      {!unauthorized && metrics.error && <ErrorNote error={metrics.error} />}
      {!unauthorized && health.error && <ErrorNote error={health.error} />}

      <div className="grid cols-3">
        <MoneyRow label="MRR" byCurrency={metrics.data?.mrr_by_currency ?? {}} />
        <MoneyRow label="ARR" byCurrency={metrics.data?.arr_by_currency ?? {}} />
        <MoneyRow label="Realized revenue" byCurrency={metrics.data?.revenue_by_currency ?? {}} />
      </div>

      <div className="grid cols-2" style={{ marginTop: "1rem" }}>
        <div className="card stat">
          <span className="label">Active subscriptions</span>
          <span className="value">{metrics.data?.active_subscriptions ?? "-"}</span>
        </div>
        <div className="card stat">
          <span className="label">Webhook health</span>
          <span className="value" style={{ fontSize: "1.1rem" }}>
            {health.data
              ? `${health.data.total} total · ${health.data.unprocessed} pending · ${health.data.failed} failed`
              : "-"}
          </span>
        </div>
      </div>

      <h2 style={{ margin: "2rem 0 1rem" }}>Subscriptions</h2>
      {subs.loading && <Loading />}
      {!unauthorized && subs.error && <ErrorNote error={subs.error} />}
      <div className="card" style={{ padding: 0, overflow: "hidden" }}>
        <table>
          <caption className="muted" style={{ padding: "0.6rem 0.8rem", textAlign: "left" }}>
            Subscriptions (manual correction)
          </caption>
          <thead>
            <tr>
              <th scope="col">Subscription</th>
              <th scope="col">Plan</th>
              <th scope="col">Currency</th>
              <th scope="col">Method</th>
              <th scope="col">Status</th>
              <th scope="col">Correct</th>
            </tr>
          </thead>
          <tbody>
            {subs.data?.length === 0 && (
              <tr>
                <td colSpan={6} className="muted">
                  No subscriptions.
                </td>
              </tr>
            )}
            {subs.data?.map((s) => (
              <tr key={s.id}>
                <td className="muted">{s.id.slice(0, 10)}…</td>
                <td style={{ color: "var(--text)" }}>{s.plan_id}</td>
                <td>{s.billing_currency ?? "-"}</td>
                <td>{s.payment_method ?? "-"}</td>
                <td>
                  <StatusPill status={s.status} />
                </td>
                <td>
                  <select
                    value={s.status}
                    disabled={pendingId === s.id}
                    onChange={(e) => handleCorrect(s, e.target.value)}
                    aria-label={`Set status for ${s.plan_id} subscription`}
                  >
                    {STATUSES.map((st) => (
                      <option key={st} value={st}>
                        {st}
                      </option>
                    ))}
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
