import { mkdirSync } from "node:fs";
import path from "node:path";
import { type Browser, chromium, type FullConfig, type Page } from "@playwright/test";
import { generateSync } from "otplib";
import { authFile, credentials, ROLES, type Role } from "./roles";

/**
 * Sign in once per role (password, then TOTP) and save storage state to e2e/.auth/<role>.json.
 * Roles without E2E_* credentials are skipped, so public-page specs still run before demo users
 * exist (SG-16). Specs that need a role use `test.use({ storageState: authFile(role) })` and
 * skip themselves when the file is missing.
 *
 * A role whose sign-in fails is reported (the page's error text and a screenshot in
 * test-results/global-setup/, never the credentials) and skipped; its specs then skip with a
 * clear reason instead of every project dying in global setup.
 */
const RESULTS = path.join(__dirname, "..", "test-results", "global-setup");
const CONSENT = encodeURIComponent(
  JSON.stringify({ version: "1.0.0", analytics: false, ts: new Date(0).toISOString() }),
);

async function waitForCaptcha(page: Page) {
  // Turnstile writes its token into a hidden input once the check passes (the test site key
  // passes on its own, but on a slow runner that can take several seconds).
  await page
    .waitForFunction(
      () =>
        Array.from(
          document.querySelectorAll<HTMLInputElement>('input[name="cf-turnstile-response"]'),
        ).some((i) => i.value.length > 0),
      undefined,
      { timeout: 30_000 },
    )
    .catch(() => undefined);
}

/** Render's free tier sleeps; wake the API first so no sign-in waits a minute on it. */
async function warmApi() {
  const api = process.env.E2E_API_URL;
  if (!api) return;
  const deadline = Date.now() + 120_000;
  while (Date.now() < deadline) {
    const ok = await fetch(`${api.replace(/\/$/, "")}/health`, {
      signal: AbortSignal.timeout(60_000),
    })
      .then((r) => r.ok)
      .catch(() => false);
    if (ok) return;
    await new Promise((r) => setTimeout(r, 5_000));
  }
  console.error("[global-setup] the API did not answer /health within 2 minutes");
}

/** New demo users see the blocking Terms and Privacy dialog once (SG-25): accept it. */
async function acceptPolicies(page: Page) {
  const dialog = page.getByRole("dialog", { name: "Please review our policies" });
  const shown = await dialog
    .waitFor({ timeout: 10_000 })
    .then(() => true)
    .catch(() => false);
  if (!shown) return;
  await dialog.getByRole("checkbox").check();
  await dialog.getByRole("button", { name: "Accept and continue" }).click();
  await dialog.waitFor({ state: "hidden", timeout: 30_000 });
}

async function alertText(page: Page): Promise<string> {
  const texts = await page
    .getByRole("alert")
    .allInnerTexts()
    .catch(() => [] as string[]);
  return (
    texts
      .map((t) => t.trim())
      .filter(Boolean)
      .join(" | ") || "(no error shown)"
  );
}

async function signIn(browser: Browser, baseURL: string, role: Role): Promise<void> {
  const creds = credentials(role);
  if (!creds) return;
  const context = await browser.newContext({ baseURL });
  // Essential-only cookie choice up front, so the banner never covers the form.
  await context.addCookies([
    { name: "sg_consent", value: CONSENT, domain: new URL(baseURL).hostname, path: "/" },
  ]);
  const page = await context.newPage();
  try {
    await page.goto("/sign-in");
    await page.getByLabel("Email").fill(creds.email);
    await page.getByLabel("Password").fill(creds.password);
    await waitForCaptcha(page);
    await page.getByRole("button", { name: "Sign in" }).click();
    const outcome = await Promise.race([
      page.waitForURL(/\/mfa\/(challenge|enroll)/, { timeout: 30_000 }).then(() => "mfa" as const),
      page
        .getByRole("alert")
        .filter({ hasText: /\S/ })
        .first()
        .waitFor({ timeout: 30_000 })
        .then(() => "error" as const),
    ]).catch(() => "timeout" as const);
    if (outcome !== "mfa") {
      throw new Error(`sign-in did not reach two-factor (${outcome}): ${await alertText(page)}`);
    }
    if (page.url().includes("/mfa/enroll")) {
      throw new Error("the demo user has no verified authenticator: run sg demo seed-demo again");
    }
    // Two tries: a code typed at the end of its 30-second window can expire in flight.
    let reached = false;
    for (let attempt = 0; attempt < 2 && !reached; attempt++) {
      const code = page.getByLabel("6-digit code");
      await code.fill(generateSync({ secret: creds.totpSecret }));
      await page.getByRole("button", { name: "Verify" }).click();
      reached = await page
        .waitForURL(/\/app/, { timeout: 60_000 })
        .then(() => true)
        .catch(() => false);
      if (!reached) await page.waitForTimeout(31_000);
    }
    if (!reached) throw new Error(`two-factor did not reach /app: ${await alertText(page)}`);
    await acceptPolicies(page);
    await context.storageState({ path: authFile(role) });
  } catch (err) {
    mkdirSync(RESULTS, { recursive: true });
    await page
      .screenshot({ path: path.join(RESULTS, `${role}.png`), fullPage: true })
      .catch(() => undefined);
    console.error(`[global-setup] ${role}: ${(err as Error).message} (at ${page.url()})`);
  } finally {
    await context.close();
  }
}

export default async function globalSetup(config: FullConfig) {
  mkdirSync(path.join(__dirname, ".auth"), { recursive: true });
  const baseURL = config.projects[0]?.use.baseURL ?? "http://localhost:3000";
  const configured = ROLES.filter((r) => credentials(r));
  if (configured.length === 0) return;

  await warmApi();
  const browser = await chromium.launch();
  for (const role of configured) await signIn(browser, baseURL, role);
  await browser.close();
}
