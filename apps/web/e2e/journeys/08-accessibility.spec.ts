import { existsSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { expectAccessible } from "../a11y";
import { authFile, type Role } from "../roles";

// SG-28 Part C: axe on every page the SG-26 journeys visit, per role. Fails on serious or
// critical WCAG 2.2 AA violations. Signed-in pages skip until the role's storage state exists
// (shared demo users, ops/runbooks/demo.md).

const PUBLIC_PAGES = [
  "/sign-in",
  "/magic-link",
  "/reset-password",
  "/trust",
  "/trust/privacy",
  "/trust/hipaa-notice",
  "/trust/accessibility",
];

const ROLE_PAGES: Record<Exclude<Role, "outsider" | "platform_admin">, string[]> = {
  technician: ["/app", "/app/log", "/app/history"],
  supervisor: ["/app", "/app/plan", "/app/scenarios", "/app/history", "/app/model"],
  dept_admin: ["/app/admin/users", "/app/admin/department", "/app/admin/audit"],
  data_steward: ["/app/imports", "/app/model"],
};

test.describe("public pages", () => {
  for (const path of PUBLIC_PAGES) {
    test(`axe: ${path}`, async ({ page }) => {
      await page.goto(path);
      await page.waitForLoadState("load");
      await expectAccessible(page, path);
    });
  }

  test("axe: cookie preferences dialog", async ({ page }) => {
    await page.goto("/trust");
    await page
      .getByRole("region", { name: "Cookie choices" })
      .getByRole("button", { name: "Preferences" })
      .click();
    // The dialog fades and zooms in (100 ms). Scanned mid-animation, its text blends with the
    // page behind it and axe reports contrast that no user sees (flake run 47600153875:
    // tablet 6 of 10, webkit 1 of 10). Scan the dialog once it has finished opening.
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    await dialog.evaluate((el) =>
      Promise.all(el.getAnimations({ subtree: true }).map((a) => a.finished)),
    );
    await expectAccessible(page, "cookie preferences");
  });
});

for (const [role, pages] of Object.entries(ROLE_PAGES) as [Role, string[]][]) {
  test.describe(`${role} pages`, () => {
    const file = authFile(role);
    test.skip(!existsSync(file), `no ${role} storage state`);
    test.use({ storageState: existsSync(file) ? file : undefined });
    for (const path of pages) {
      test(`axe: ${path}`, async ({ page }) => {
        await page.goto(path);
        await page.waitForLoadState("load");
        await page.waitForTimeout(1500); // data loads after the shell
        await expectAccessible(page, `${role} ${path}`);
      });
    }
  });
}
