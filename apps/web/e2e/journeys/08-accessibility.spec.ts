import { existsSync } from "node:fs";
import { test } from "@playwright/test";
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
