import type { Page } from "@playwright/test";
import { expect, test } from "@playwright/test";
import { asRole, essentialOnly, pageAs } from "./helpers";

// SG-26 journey 3: technician logs a shift with the overtime helper and submits; a supervisor
// approves; the technician can no longer edit it.
asRole("technician");

// A department logs each date once, and every browser project and retry logs its own shift on
// the shared staging department. So each attempt picks a random past day before the 90-day demo
// history (no demo rows there); `sg demo reset-demo` removes these shifts afterwards.
function freshShiftDate(): string {
  const daysAgo = 120 + Math.floor(Math.random() * 3000);
  return new Date(Date.now() - daysAgo * 86_400_000).toISOString().slice(0, 10);
}

/** History lists the last 60 days by default: narrow it to the one day. */
async function showOnly(page: Page, date: string) {
  await page.getByLabel("From", { exact: true }).fill(date);
  await page.getByLabel("To", { exact: true }).fill(date);
}

test("technician logs, supervisor approves, the row locks", async ({ page, browser }) => {
  const date = freshShiftDate();
  await page.goto("/app/log");
  await essentialOnly(page);
  await page.getByLabel("Shift date").fill(date);
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByLabel("Overtime labor-hours past 3:00 PM").fill("3.5");
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Submit for approval" }).click();
  await expect(page.getByText("Shift submitted for approval")).toBeVisible();

  const sup = await pageAs(browser, "supervisor");
  await sup.goto("/app/history");
  await showOnly(sup, date);
  await sup.getByRole("checkbox", { name: `Select ${date}` }).check();
  await sup.getByRole("button", { name: "Approve selected (1)" }).click();
  await sup.getByRole("dialog").getByRole("button", { name: "Approve", exact: true }).click();
  await expect(sup.getByText("1 shift approved")).toBeVisible();

  await page.goto("/app/history");
  await showOnly(page, date);
  // Staging also holds simulated history on old dates: the logged shift is the real row.
  const mine = page.getByRole("row").filter({ hasText: date }).filter({ hasNotText: "Simulated" });
  await expect(mine.getByText("Approved")).toBeVisible();
  await expect(mine).toContainText("3.5");
  await mine.getByRole("button", { name: `Open details for ${date}` }).click();
  await expect(page.getByRole("button", { name: /^Edit/ })).toHaveCount(0);
});
