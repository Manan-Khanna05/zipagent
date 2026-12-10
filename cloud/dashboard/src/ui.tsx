// Shared presentational pieces used by both the customer and admin pages.

export function PageHead({ eyebrow, title, sub }: { eyebrow: string; title: string; sub?: string }) {
  return (
    <header className="page-head">
      <div className="eyebrow">{eyebrow}</div>
      <h1>{title}</h1>
      {sub && <p>{sub}</p>}
    </header>
  );
}

export function StatusPill({ status }: { status: string }) {
  return <span className={`pill ${status}`}>{status.replaceAll("_", " ")}</span>;
}

export function Loading() {
  return (
    <p className="muted" role="status">
      Loading...
    </p>
  );
}

export function ErrorNote({ error }: { error: Error }) {
  return (
    <div className="notice err" role="alert">
      {error.message}
    </div>
  );
}
