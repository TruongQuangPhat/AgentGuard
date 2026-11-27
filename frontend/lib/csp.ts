function apiOrigin(apiBase: string | undefined): string | null {
  if (!apiBase) return null;
  try {
    return new URL(apiBase).origin;
  } catch {
    return null;
  }
}

/** Content-Security-Policy header value; `'unsafe-eval'` and `ws:` (HMR) only when `dev`. */
export function buildCsp({ apiBase, dev }: { apiBase: string | undefined; dev: boolean }): string {
  const origin = apiOrigin(apiBase);
  const connect = ["'self'", ...(origin ? [origin] : []), ...(dev ? ["ws:"] : [])];
  const script = ["'self'", "'unsafe-inline'", ...(dev ? ["'unsafe-eval'"] : [])];

  return [
    "default-src 'self'",
    `script-src ${script.join(" ")}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data:",
    "font-src 'self'",
    `connect-src ${connect.join(" ")}`,
    "object-src 'none'",
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
  ].join("; ");
}
