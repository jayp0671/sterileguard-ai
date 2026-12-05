import { expect, test } from "@playwright/test";
import { generateSync } from "otplib";
import { asRole } from "./helpers";

// SG-26 journey 1: invite -> accept -> password -> TOTP -> forecast page. Runs only against the
// local Supabase stack (the invite email is read from its mail catcher), never staging.
const MAILPIT = process.env.E2E_MAILPIT_URL ?? "http://127.0.0.1:54324";
test.skip(
  process.env.E2E_LOCAL_STACK !== "1",
  "needs the local Supabase stack (E2E_LOCAL_STACK=1)",
);
// The department admin's session from global setup sends the invite.
asRole("dept_admin");

test("a new user is invited, sets a password, enrolls TOTP and lands on the forecast", async ({
  page,
  request,
}) => {
  // example.com (RFC 2606): the API rejects reserved names such as .test. The mail only ever
  // reaches the local mail catcher.
  const email = `e2e-onboard-${Date.now()}@example.com`;
  await page.goto("/app/admin/users");
  await page.getByRole("button", { name: "Invite" }).click();
  await page.getByLabel("Work email").fill(email);
  await page.getByLabel("Role").selectOption("technician");
  await page.getByRole("button", { name: "Send invite" }).click();
  await expect(page.getByText("Invite sent")).toBeVisible();

  // Mailpit (Supabase CLI 2.x) API; older CLIs used Inbucket at the same port.
  let link: string | undefined;
  await expect
    .poll(
      async () => {
        const res = await request.get(
          `${MAILPIT}/api/v1/search?query=to:${encodeURIComponent(email)}`,
        );
        const id = (await res.json()).messages?.[0]?.ID;
        if (!id) return null;
        const msg = await (await request.get(`${MAILPIT}/api/v1/message/${id}`)).json();
        link = /href="([^"]*(?:auth\/confirm\?[^"]*type=invite|accept-invite)[^"]*)"/
          .exec(msg.HTML ?? "")?.[1]
          ?.replaceAll("&amp;", "&");
        return link ?? null;
      },
      { timeout: 30_000 },
    )
    .not.toBeNull();

  // A separate browser with no session: contexts created here would otherwise inherit the
  // admin's storage state from asRole, and accept-invite would change the admin's password.
  const fresh = await page
    .context()
    .browser()
    ?.newContext({
      storageState: { cookies: [], origins: [] },
    });
  const p = await fresh!.newPage();
  await p.goto(link!);
  await p.getByLabel("New password").fill("Corr3ct-Horse-Battery!");
  await p.getByLabel("Confirm password").fill("Corr3ct-Horse-Battery!");
  await p.getByRole("button", { name: /set password/i }).click();
  await p.waitForURL(/\/mfa\/enroll/);
  const secret = await p.getByTestId("totp-secret").innerText();
  await p.getByLabel("6-digit code").fill(generateSync({ secret: secret.replaceAll(" ", "") }));
  await p.getByRole("button", { name: "Verify" }).click();
  // Enrollment ends on a "Two-factor is on" step that offers a backup authenticator.
  await expect(p.getByRole("heading", { name: "Two-factor is on" })).toBeVisible();
  await p.getByRole("button", { name: "Continue" }).click();
  await p.waitForURL(/\/app$/);
  // A new account accepts the policies before using the app.
  const policies = p.getByRole("dialog", { name: "Please review our policies" });
  await policies.getByRole("checkbox").check();
  await policies.getByRole("button", { name: "Accept and continue" }).click();
  await expect(policies).toBeHidden();
  // The forecast page's heading is the date ("Tomorrow, ..."), so check the page itself.
  await expect(p.getByRole("link", { name: "Forecast", exact: true })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(p.getByRole("heading", { level: 1, name: /^Tomorrow, / })).toBeVisible();
});
