import { expect, type Page, test } from "@playwright/test";
import { me, NOW } from "./fixtures";
import { MOCK_URL } from "./mock-backend";
import { signIn } from "./sign-in";

/**
 * Visual regression (SG-31 Part C, plan §15.3): the style page and the three planning screens,
 * in light and dark, in the `xx` pseudo-locale (long, accented text) and right to left.
 * Data comes from the mock backend; the clock is fixed to the evening before the target date.
 * Max difference 0.1% of pixels (playwright.visual.config.ts).
 */

// Each screen is checked in one locale, so no service worker may answer in place of the routes.
test.use({ serviceWorkers: "block" });

const PAGES = [
  { name: "style", path: "/app/style", ready: "main" },
  { name: "forecast", path: "/app", ready: "[data-testid=forecast-card], main h1" },
  { name: "plan", path: "/app/plan", ready: "form" },
  { name: "scenarios", path: "/app/scenarios", ready: "main h1" },
  { name: "notifications", path: "/app/notifications", ready: "main h1" },
] as const;

type Variant = { name: string; colorScheme: "light" | "dark"; locale: string };

const VARIANTS: Variant[] = [
  { name: "light", colorScheme: "light", locale: "en" },
  { name: "dark", colorScheme: "dark", locale: "en" },
  { name: "pseudo", colorScheme: "light", locale: "xx" },
  ...(process.env.VISUAL_RTL_LOCALE
    ? [{ name: "rtl", colorScheme: "light" as const, locale: process.env.VISUAL_RTL_LOCALE }]
    : []),
];

async function settle(page: Page) {
  // Not "networkidle": the dev-mode pseudo-locale keeps a connection open. Skeletons mark loading.
  await expect(page.locator("[aria-busy=true]")).toHaveCount(0, { timeout: 15_000 });
  await page.evaluate(() => document.fonts.ready);
  // Charts draw with a short JavaScript animation; toHaveScreenshot then waits for two equal frames.
  await page.waitForTimeout(1500);
}

for (const variant of VARIANTS) {
  test.describe(variant.name, () => {
    test.use({ colorScheme: variant.colorScheme });

    for (const p of PAGES) {
      test(`${p.name}`, async ({ page, context, baseURL }) => {
        await page.clock.setFixedTime(new Date(NOW));
        await signIn(context, baseURL ?? "http://localhost:3200", variant.locale);
        // The app switches to the profile's locale, so the profile says the variant's locale
        // (the pseudo-locale renders as English and keeps "en").
        const locale = variant.locale === "xx" ? "en" : variant.locale;
        await page.route(`${MOCK_URL}/v1/me`, (route) =>
          route.fulfill({ json: { ...me, locale } }),
        );
        await page.goto(p.path);
        await expect(page).toHaveURL(new RegExp(`${p.path}$`));
        await page.locator(p.ready).first().waitFor();
        await settle(page);
        await expect(page).toHaveScreenshot(`${p.name}-${variant.name}.png`, { fullPage: true });
      });
    }
  });
}
