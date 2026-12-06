import { existsSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { authFile } from "../roles";

// SG-26 journey 7: cookie banner without analytics, idle timeout, language switch.
const POSTHOG = /posthog\.com|i\.posthog/;

test("Essential only makes zero requests to the PostHog host", async ({ page }) => {
  const hits: string[] = [];
  page.on("request", (r) => {
    if (POSTHOG.test(r.url())) hits.push(r.url());
  });
  await page.goto("/trust");
  const banner = page.getByRole("region", { name: "Cookie choices" });
  await expect(banner).toBeVisible();
  await banner.getByRole("button", { name: "Essential only" }).click();
  await expect(banner).toHaveCount(0);
  await page.goto("/trust/privacy");
  await page.goto("/sign-in");
  await page.waitForLoadState("load");
  await page.waitForTimeout(2000); // let late scripts fire (dev HMR and Turnstile never go idle)
  expect(hits).toEqual([]);
  const consent = (await page.context().cookies()).find((c) => c.name === "sg_consent");
  expect(JSON.parse(decodeURIComponent(consent?.value ?? "{}")).analytics).toBe(false);
});

test("footer notice and legal links are on public pages", async ({ page }) => {
  await page.goto("/trust/hipaa-notice");
  await expect(
    page.getByText("Academic prototype. Not for clinical use. Do not enter patient information."),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "HIPAA Notice" })).toBeVisible();
  await expect(
    page.getByText("Template for an academic prototype. Not legal advice."),
  ).toBeVisible();
  const txt = await page.request.get("/.well-known/security.txt");
  expect(await txt.text()).toMatch(/^Contact: /m);
});

test.describe("idle timeout", () => {
  const file = authFile("technician");
  test.skip(!existsSync(file), "no technician storage state");
  // The app's service worker (PWA) claims the page once it activates. WebKit does not pass a
  // controlled page's requests through page.route, so the logout below sometimes reached the
  // server after all (flake run 47609997199: webkit passed 3 times, then every technician
  // spec ran signed out). With no service worker every request is routed, as in Chromium.
  test.use({ storageState: existsSync(file) ? file : undefined, serviceWorkers: "block" });

  test("warns at 14 minutes and signs out at 15", async ({ page }) => {
    // The idle sign-out revokes its session on the server, and this page uses the technician
    // session that global setup shares with every technician spec. Revoked, it signed out
    // journey 3 and every later repeat of this test (flake run 47600153875: 9 of 10 failed).
    // Answer the logout call here instead and check the app made it.
    const logouts: string[] = [];
    await page.route("**/auth/v1/logout**", async (route) => {
      logouts.push(route.request().url());
      await route.fulfill({ status: 204 });
    });
    await page.clock.install();
    await page.goto("/app");
    // The idle timer starts when the page hydrates; WebKit can hydrate after `load`, and a jump
    // before that only moves its starting point. React marks hydrated nodes with a fiber key.
    // (Opening the command palette instead crashes the page under the fake clock.)
    await page.waitForFunction(() => {
      const main = document.querySelector("main");
      return main !== null && Object.keys(main).some((k) => k.startsWith("__reactFiber"));
    });
    await page.clock.fastForward("14:01");
    await expect(page.getByRole("dialog", { name: "Still there?" })).toBeVisible();
    await page.clock.fastForward("01:00");
    await page.waitForURL(/\/sign-in/);
    expect(logouts).toHaveLength(1);
  });
});

// SG-27: the footer language picker switches the UI to Spanish and remembers it.
test("switching to Spanish updates the UI", async ({ page }) => {
  await page.goto("/sign-in");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await page.getByLabel("Language").selectOption("es");
  await expect(page.getByRole("heading", { name: "Iniciar sesión" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "es");
  await expect(page.getByRole("link", { name: "Privacidad" })).toBeVisible();
  await expect(page.getByLabel("Correo electrónico")).toBeVisible();
  const cookie = (await page.context().cookies()).find((c) => c.name === "NEXT_LOCALE");
  expect(cookie?.value).toBe("es");
  await page.goto("/trust");
  await expect(page.getByRole("link", { name: "Centro de confianza" })).toBeVisible();
  await page.getByLabel("Idioma").selectOption("en");
  await expect(page.getByRole("link", { name: "Trust Center" })).toBeVisible();
});
