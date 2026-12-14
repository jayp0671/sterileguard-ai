import { existsSync } from "node:fs";
import { expect, type Page, test } from "@playwright/test";
import { authFile } from "./roles";

// SG-28 regression: on v1.0.1 opening the command palette threw an uncaught TypeError
// ("reading 'subscribe'") and /app fell into the error screen. Both ways in must open it.
const file = authFile("supervisor");
test.skip(!existsSync(file), "no supervisor storage state; set E2E_SUPERVISOR_* env vars");
test.use({ storageState: existsSync(file) ? file : undefined });

function trackPageErrors(page: Page) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  return errors;
}

async function expectPaletteWorks(page: Page) {
  const dialog = page.getByRole("dialog", { name: "Command palette" });
  await expect(dialog).toBeVisible();
  await dialog.getByPlaceholder("Go to a page or run a command").fill("recent shifts");
  await expect(dialog.getByRole("option", { name: /Open recent shifts/ })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
}

for (const path of ["/app", "/app/history"]) {
  test(`palette opens with Ctrl+K and the header button on ${path}`, async ({ page }) => {
    const errors = trackPageErrors(page);
    await page.goto(path);
    const goTo = page.getByRole("button", { name: /Go to/ });
    await expect(goTo).toBeVisible();

    await page.keyboard.press("Control+k");
    await expectPaletteWorks(page);

    await goTo.click();
    await expectPaletteWorks(page);

    await expect(page.getByText("This page couldn't load")).toHaveCount(0);
    expect(errors).toEqual([]);
  });
}
