import { expect, type Page, test } from "@playwright/test";
import { PORT as VISUAL_MOCK_PORT } from "./mock-backend";
import { signIn } from "./sign-in";

/**
 * Offline PWA (SG-32 Part B), against the production build the visual suite already makes
 * (`uv run sg test visual`), so the service worker from `serwist build` is there.
 */
test.use({ serviceWorkers: "allow" });

async function controlled(page: Page) {
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  // clientsClaim() hands this page to the worker; a reload makes sure it controls it.
  if (!(await page.evaluate(() => Boolean(navigator.serviceWorker.controller)))) {
    await page.reload();
  }
  await expect
    .poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller)))
    .toBe(true);
}

test("the manifest starts at /app in standalone mode", async ({ request }) => {
  const res = await request.get("/manifest.webmanifest");
  expect(res.ok()).toBe(true);
  const manifest = await res.json();
  expect(manifest.start_url).toBe("/app");
  expect(manifest.display).toBe("standalone");
});

test("a page that cannot load shows the offline page", async ({ page, context }) => {
  await page.goto("/trust");
  await controlled(page);
  await context.setOffline(true);
  await page.goto("/trust/privacy");
  await expect(page.getByRole("heading", { name: "You are offline" })).toBeVisible();
  await context.setOffline(false);
});

test("API and auth responses are never cached", async ({ page, context, baseURL }) => {
  await signIn(context, baseURL ?? "", "en");
  await page.goto("/app");
  await controlled(page);
  await page.goto("/app");
  await expect(page.locator("[aria-busy=true]")).toHaveCount(0, { timeout: 15_000 });
  const cached = await page.evaluate(async () => {
    const urls: string[] = [];
    for (const name of await caches.keys()) {
      const cache = await caches.open(name);
      for (const req of await cache.keys()) urls.push(req.url);
    }
    return urls;
  });
  expect(cached.length).toBeGreaterThan(0);
  const origin = new URL(baseURL ?? "").origin;
  for (const url of cached) {
    expect(url.startsWith(origin), url).toBe(true);
    expect(url, url).not.toContain(`:${VISUAL_MOCK_PORT}`);
    expect(new URL(url).pathname.startsWith("/app"), url).toBe(false);
  }
});

test("the app bar says when the device is offline", async ({ page, context, baseURL }) => {
  await signIn(context, baseURL ?? "", "en");
  await page.goto("/app");
  await expect(page.locator("[aria-busy=true]")).toHaveCount(0, { timeout: 15_000 });
  await context.setOffline(true);
  await expect(page.getByRole("status").filter({ hasText: "Offline" })).toBeVisible();
  await context.setOffline(false);
  await expect(page.getByRole("status").filter({ hasText: "Offline" })).toHaveCount(0);
});
