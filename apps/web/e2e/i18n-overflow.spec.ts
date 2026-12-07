import { existsSync, mkdirSync } from "node:fs";
import path from "node:path";
import { expect, type Page, test } from "@playwright/test";
import { authFile, type Role } from "./roles";

// SG-27: layout check for translated text. Each page renders in the `xx` pseudo-locale
// (accented, ~30% longer, bracketed; `sg i18n pseudo`) and in Spanish, on a phone and a desktop
// width. Fails when the page scrolls sideways; clipped controls and text that skipped
// translation are reported as annotations. Full-page screenshots land in
// test-results/i18n-screenshots for the CI artifact. Run against `next start` with a non-production
// NEXT_PUBLIC_APP_ENV, since the pseudo-locale is off in production.

const OUT = path.join(__dirname, "..", "test-results", "i18n-screenshots");
// Arabic (the right-to-left check) is switched off with the other partial languages (ENABLED_LOCALES).
const LOCALES = ["xx", "es"] as const;
const WIDTHS = [375, 1280] as const;

const PUBLIC_PAGES = [
  "/sign-in",
  "/magic-link",
  "/reset-password",
  "/accept-invite",
  "/trust",
  "/trust/privacy",
];
const ROLE_PAGES: Partial<Record<Role, string[]>> = {
  supervisor: ["/app", "/app/plan", "/app/scenarios", "/app/history", "/app/model"],
  technician: ["/app/log"],
  dept_admin: ["/app/admin/users", "/app/admin/audit"],
  data_steward: ["/app/imports"],
};

type Findings = { overflowX: number; clipped: string[]; untranslated: string[] };

/** Measure the page in the browser: sideways scroll, clipped controls, unbracketed text. */
function inspect(page: Page, pseudo: boolean): Promise<Findings> {
  return page.evaluate((isPseudo) => {
    const doc = document.documentElement;
    const overflowX = Math.max(0, doc.scrollWidth - window.innerWidth);
    const clipped: string[] = [];
    for (const el of document.querySelectorAll<HTMLElement>(
      "button, a, label, th, h1, h2, h3, [role=tab], [role=menuitem]",
    )) {
      // Skip hidden and visually hidden (sr-only) elements.
      if (el.offsetParent === null || el.clientWidth <= 2) continue;
      if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== "visible") {
        clipped.push((el.textContent ?? "").trim().slice(0, 60));
      }
    }
    const untranslated: string[] = [];
    if (isPseudo) {
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let n = walker.nextNode(); n; n = walker.nextNode()) {
        const text = (n.textContent ?? "").trim();
        const parent = n.parentElement;
        if (!parent || !/[A-Za-z]{3}/.test(text) || parent.closest("[lang=en], script, style"))
          continue;
        if (parent.offsetParent === null || /\[|\]|~/.test(text)) continue;
        if (/^SterileGuard( AI)?$/.test(text)) continue;
        untranslated.push(text.slice(0, 60));
      }
    }
    return { overflowX, clipped, untranslated };
  }, pseudo);
}

async function check(page: Page, route: string, locale: string, width: number) {
  const base = test.info().project.use.baseURL ?? "http://localhost:3000";
  await page.setViewportSize({ width, height: 900 });
  await page.context().addCookies([{ name: "NEXT_LOCALE", value: locale, url: base }]);
  await page.goto(route);
  // Not networkidle: the Turnstile widget on the auth pages keeps polling.
  await page.waitForLoadState("load");
  await page.waitForTimeout(800);
  mkdirSync(OUT, { recursive: true });
  const name = `${locale}-${width}-${route.replace(/^\//, "").replace(/\//g, "_") || "root"}.png`;
  await page.screenshot({ path: path.join(OUT, name), fullPage: true });
  const found = await inspect(page, locale === "xx");
  const info = test.info();
  if (found.clipped.length)
    info.annotations.push({ type: "clipped", description: found.clipped.join(" | ") });
  if (found.untranslated.length)
    info.annotations.push({
      type: "untranslated",
      description: [...new Set(found.untranslated)].join(" | "),
    });
  expect(found.overflowX, `${route} scrolls sideways by ${found.overflowX}px`).toBeLessThanOrEqual(
    1,
  );
}

for (const locale of LOCALES) {
  for (const width of WIDTHS) {
    test.describe(`${locale} at ${width}px`, () => {
      for (const route of PUBLIC_PAGES) {
        test(`public ${route}`, async ({ page }) => {
          await check(page, route, locale, width);
        });
      }
      for (const [role, routes] of Object.entries(ROLE_PAGES) as [Role, string[]][]) {
        test.describe(role, () => {
          const file = authFile(role);
          test.skip(!existsSync(file), `no ${role} storage state`);
          test.use({ storageState: existsSync(file) ? file : undefined });
          for (const route of routes) {
            test(`${role} ${route}`, async ({ page }) => {
              await check(page, route, locale, width);
            });
          }
        });
      }
    });
  }
}
