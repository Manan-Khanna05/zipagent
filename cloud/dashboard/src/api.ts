// Typed client for the ZipAgent cloud API. The bearer token lives only in
// sessionStorage (cleared when the tab closes); no secret is ever hardcoded.

const TOKEN_KEY = "za_token";

export function getToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) sessionStorage.setItem(TOKEN_KEY, token);
  else sessionStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

// Called on any 401 so the auth layer can drop the stale token and route back
// to login, instead of leaving the user stuck on an error note.
let unauthorizedHandler: (() => void) | null = null;
export function setUnauthorizedHandler(fn: (() => void) | null): void {
  unauthorizedHandler = fn;
}

// FastAPI returns `detail` as a string for HTTPException but as an array of
// objects for request-validation (422) errors. Rendering the array as a React
// child throws, so collapse it to a string here.
function messageFromDetail(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((d) => (d && typeof d === "object" && "msg" in d ? String((d as { msg: unknown }).msg) : String(d)))
      .join("; ");
  }
  return fallback;
}

type Method = "GET" | "POST" | "PATCH";

async function request<T>(path: string, method: Method = "GET", body?: unknown): Promise<T> {
  const token = getToken();
  const res = await fetch(path, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let message = res.statusText || "Request failed";
    try {
      const data = (await res.json()) as { detail?: unknown };
      message = messageFromDetail(data.detail, message);
    } catch {
      // non-JSON error body; keep statusText
    }
    if (res.status === 401) unauthorizedHandler?.();
    throw new ApiError(res.status, message);
  }
  if (res.status === 204) return undefined as T;
  try {
    return (await res.json()) as T;
  } catch {
    return undefined as T;
  }
}

// --- shared models ---------------------------------------------------------

export interface PlanInfo {
  plan_id: string;
  name: string;
  device_limit: number;
  features: string[];
  future_features: string[];
}

export interface Catalog {
  env: string;
  paddle_client_token: string;
  plans: PlanInfo[];
}

export interface Account {
  id: string;
  email: string;
  role: string;
  mfa_enabled: boolean;
  has_paddle_customer: boolean;
}

export interface SubscriptionMe {
  id: string;
  plan_id: string;
  status: string;
  billing_cycle: string | null;
  billing_currency: string | null;
  payment_method: string | null;
  reauth_required: boolean;
}

export interface Payment {
  id: string;
  status: string;
  currency: string;
  amount_minor: number;
  tax_minor: number;
  occurred_at: string | null;
}

export interface DeviceRow {
  id: string;
  install_id: string;
  name: string | null;
  platform: string | null;
  status: string;
}

export interface AdminMetrics {
  mrr_by_currency: Record<string, number>;
  arr_by_currency: Record<string, number>;
  revenue_by_currency: Record<string, number>;
  active_subscriptions: number;
}

export interface WebhookHealth {
  total: number;
  unprocessed: number;
  failed: number;
}

export interface AdminSub {
  id: string;
  user_id: string;
  plan_id: string;
  status: string;
  billing_currency: string | null;
  payment_method: string | null;
}

// --- endpoints -------------------------------------------------------------

export const api = {
  catalog: (): Promise<Catalog> => request("/v1/catalog"),
  account: (): Promise<Account> => request("/v1/account"),
  subscription: (): Promise<SubscriptionMe> => request("/v1/subscriptions/me"),
  billing: (): Promise<Payment[]> => request("/v1/billing/history"),
  devices: (): Promise<DeviceRow[]> => request("/v1/devices"),
  reauthorize: (subId: string): Promise<{ checkout_url: string | null }> =>
    request(`/v1/subscriptions/${subId}/reauthorize`, "POST"),
  adminLogin: (email: string, password: string, code: string): Promise<{ access_token: string }> =>
    request("/v1/admin/login", "POST", { email, password, code }),
  adminMetrics: (): Promise<AdminMetrics> => request("/v1/admin/metrics"),
  adminWebhookHealth: (): Promise<WebhookHealth> => request("/v1/admin/webhooks/health"),
  adminSubs: (): Promise<AdminSub[]> => request("/v1/admin/subscriptions"),
  adminCorrect: (subId: string, status: string): Promise<AdminSub> =>
    request(`/v1/admin/subscriptions/${subId}`, "PATCH", { status }),
};

// Only follow a server-supplied redirect if it is a well-formed https URL
// (defense in depth against an open-redirect or javascript: scheme).
export function isSafeRedirect(url: string): boolean {
  try {
    return new URL(url).protocol === "https:";
  } catch {
    return false;
  }
}

// Format a minor-unit amount for display, honoring the currency's own number of
// fraction digits (JPY has 0, KWD has 3, most have 2).
export function formatMoney(amountMinor: number, currency: string): string {
  try {
    const fmt = new Intl.NumberFormat(undefined, { style: "currency", currency });
    const digits = fmt.resolvedOptions().maximumFractionDigits ?? 2;
    return fmt.format(amountMinor / 10 ** digits);
  } catch {
    return `${(amountMinor / 100).toFixed(2)} ${currency}`;
  }
}
