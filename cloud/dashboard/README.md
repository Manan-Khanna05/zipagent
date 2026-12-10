# ZipAgent dashboard

Customer + admin dashboards for the ZipAgent cloud backend, built with React +
Vite + TypeScript. Dark "violet luxury" theme. It is a pure SPA that talks to the
backend `/v1` API; it ships no secret of its own.

## Run (dev)

```bash
npm install
# Point the dev proxy at your running backend (default http://localhost:8000):
# VITE_API_PROXY=http://localhost:8000
npm run dev
```

Open http://localhost:5173. The dev server proxies `/v1/*` to the backend.

## Build

```bash
npm run build     # type-checks then builds to dist/
npm run preview   # serve the production build locally
```

## Pages

- **Customer**: Overview, Subscription (with UPI re-authorization), Billing
  history, Devices, Account.
- **Admin** (`/admin`): MRR/ARR/revenue per currency, active subscriptions,
  webhook health, and audit-logged manual entitlement correction. Requires an
  admin MFA session from `/admin/login`.

## Auth note (interim)

The customer login screen currently accepts a backend-minted bearer token
(stored in `sessionStorage`), because the full customer login/registration flow
is a later milestone. The admin flow is complete: password + TOTP at
`/admin/login` returns a short-lived admin token. For production, move session
handling to httpOnly secure cookies (see `cloud/docs/SETUP.md`).
