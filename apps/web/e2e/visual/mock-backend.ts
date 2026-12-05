/**
 * Mock Supabase Auth and API for the visual tests (SG-31 Part C). One HTTP server answers both:
 * the app is built with NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_API_URL pointing here, so pages
 * render signed in (aal2, one verified TOTP factor) with fixed synthetic data and no network.
 *
 * Started by the visual config's global setup. Port: VISUAL_MOCK_PORT, default 54399.
 * The session is not signed: Supabase's client decodes the JWT without checking it, and nothing
 * here is reachable from outside the test machine.
 */
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { postRoutes, routes, USER_ID } from "./fixtures";

export const PORT = Number(process.env.VISUAL_MOCK_PORT ?? 54399);
export const MOCK_URL = `http://127.0.0.1:${PORT}`;
const FAR_FUTURE = 4102444800; // 2100-01-01, so the client never refreshes on its own

const b64url = (s: string) => Buffer.from(s).toString("base64url");

const user = {
  id: USER_ID,
  aud: "authenticated",
  role: "authenticated",
  email: "visual@example.test",
  app_metadata: { provider: "email" },
  user_metadata: {},
  created_at: "2026-10-01T12:00:00Z",
  factors: [
    {
      id: "00000000-0000-4000-8000-0000000000fa",
      factor_type: "totp",
      status: "verified",
      friendly_name: "visual",
      created_at: "2026-10-01T12:00:00Z",
      updated_at: "2026-10-01T12:00:00Z",
    },
  ],
};

export function accessToken(): string {
  const header = b64url(JSON.stringify({ alg: "HS256", typ: "JWT" }));
  const payload = b64url(
    JSON.stringify({
      sub: USER_ID,
      aud: "authenticated",
      role: "authenticated",
      aal: "aal2",
      amr: [{ method: "totp", timestamp: 1790000000 }],
      session_id: "visual-session",
      exp: FAR_FUTURE,
    }),
  );
  return `${header}.${payload}.visual-unsigned`;
}

export function session() {
  return {
    access_token: accessToken(),
    refresh_token: "visual-refresh",
    token_type: "bearer",
    expires_in: FAR_FUTURE - Math.floor(Date.now() / 1000),
    expires_at: FAR_FUTURE,
    user,
  };
}

/** The @supabase/ssr cookie for this URL: sb-<first host label>-auth-token, base64url JSON. */
export function sessionCookie(): { name: string; value: string } {
  const ref = new URL(MOCK_URL).hostname.split(".")[0];
  return { name: `sb-${ref}-auth-token`, value: `base64-${b64url(JSON.stringify(session()))}` };
}

function send(req: IncomingMessage, res: ServerResponse, status: number, body?: unknown) {
  res.writeHead(status, {
    // Bearer tokens in headers, never cookies: no credentials mode, so any origin is safe here.
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET,POST,PUT,PATCH,DELETE,OPTIONS",
    "Access-Control-Allow-Headers": req.headers["access-control-request-headers"] ?? "*",
    "Content-Type": status >= 400 ? "application/problem+json" : "application/json",
  });
  res.end(body === undefined ? undefined : JSON.stringify(body));
}

export function handle(req: IncomingMessage, res: ServerResponse): void {
  const url = new URL(req.url ?? "/", MOCK_URL);
  const path = url.pathname;
  if (req.method === "OPTIONS") return send(req, res, 204);
  if (path === "/auth/v1/user") return send(req, res, 200, user);
  if (path === "/auth/v1/token") return send(req, res, 200, session());
  if (path === "/auth/v1/logout") return send(req, res, 204);
  if (path === "/auth/v1/factors") return send(req, res, 200, user.factors);
  if (req.method === "GET" && path in routes) return send(req, res, 200, routes[path]);
  if (req.method === "POST" && path in postRoutes) return send(req, res, 200, postRoutes[path]);
  // Writes are not part of a screenshot; record them so a test that triggers one is visible.
  console.warn(`[visual-mock] unhandled ${req.method} ${path}`);
  return send(req, res, 404, {
    type: "https://sterileguard.dev/problems/not-found",
    title: "Not found in the visual mock",
    status: 404,
  });
}

/** Start the mock; the returned function stops it (Playwright global setup and teardown). */
export function startMock(): Promise<() => Promise<void>> {
  const server = createServer(handle);
  return new Promise((resolve) => {
    server.listen(PORT, "127.0.0.1", () =>
      resolve(() => new Promise<void>((done) => server.close(() => done()))),
    );
  });
}
