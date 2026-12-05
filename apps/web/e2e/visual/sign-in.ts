import type { BrowserContext } from "@playwright/test";
import { sessionCookie } from "./mock-backend";

/** Signs in against the mock backend: its session cookie plus the app's own cookies. */
export async function signIn(context: BrowserContext, baseURL: string, locale: string) {
  const { name, value } = sessionCookie();
  const url = new URL(baseURL);
  const common = { domain: url.hostname, path: "/", sameSite: "Lax" as const };
  await context.addCookies([
    { name, value, ...common },
    { name: "sg_session_started_at", value: String(Date.now()), ...common },
    { name: "NEXT_LOCALE", value: locale, ...common },
    {
      name: "sg_consent",
      value: encodeURIComponent(
        JSON.stringify({ version: "1.0.0", analytics: false, ts: "2026-10-01T12:00:00Z" }),
      ),
      ...common,
    },
  ]);
}
