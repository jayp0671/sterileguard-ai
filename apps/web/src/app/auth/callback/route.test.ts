import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

const supabase = {
  auth: {
    exchangeCodeForSession: vi.fn(),
    signOut: vi.fn(),
    mfa: { getAuthenticatorAssuranceLevel: vi.fn() },
  },
  rpc: vi.fn(),
};
vi.mock("@/lib/supabase/server", () => ({ createClient: async () => supabase }));

const { GET } = await import("./route");

const call = (query: string) =>
  GET(new NextRequest(`https://app.example.test/auth/callback?${query}`));
const location = (res: Response) => {
  const url = new URL(res.headers.get("location") ?? "");
  return url.pathname + url.search;
};

beforeEach(() => {
  vi.resetAllMocks();
  supabase.auth.exchangeCodeForSession.mockResolvedValue({ error: null });
  supabase.auth.signOut.mockResolvedValue({ error: null });
  supabase.rpc.mockResolvedValue({ data: true, error: null });
  supabase.auth.mfa.getAuthenticatorAssuranceLevel.mockResolvedValue({
    data: { currentLevel: "aal1", nextLevel: "aal2" },
  });
});

describe("OAuth callback (SG-32 Part C)", () => {
  it("sends an invited person with an authenticator to the TOTP challenge, keeping next", async () => {
    const res = await call("code=abc&next=%2Fapp%2Fplan");
    expect(location(res)).toBe("/mfa/challenge?next=%2Fapp%2Fplan");
    expect(supabase.rpc).toHaveBeenCalledWith("is_invited");
    expect(res.headers.get("set-cookie")).toContain("sg_session_started_at=");
  });

  it("sends an invited person without an authenticator to enrolment", async () => {
    supabase.auth.mfa.getAuthenticatorAssuranceLevel.mockResolvedValue({
      data: { currentLevel: "aal1", nextLevel: "aal1" },
    });
    expect(location(await call("code=abc"))).toBe("/mfa/enroll?next=%2Fapp");
  });

  it("signs out someone who was never invited", async () => {
    supabase.rpc.mockResolvedValue({ data: false, error: null });
    const res = await call("code=abc");
    expect(supabase.auth.signOut).toHaveBeenCalledWith({ scope: "local" });
    expect(location(res)).toBe("/sign-in?reason=uninvited");
    expect(res.headers.get("set-cookie") ?? "").not.toContain("sg_session_started_at=");
  });

  it("treats a failed invite check as not invited", async () => {
    supabase.rpc.mockResolvedValue({ data: null, error: { message: "boom" } });
    expect(location(await call("code=abc"))).toBe("/sign-in?reason=uninvited");
    expect(supabase.auth.signOut).toHaveBeenCalled();
  });

  it("reports Supabase's sign-ups-off refusal as not invited", async () => {
    supabase.auth.exchangeCodeForSession.mockResolvedValue({
      error: { code: "validation_failed", message: "invalid auth code" },
    });
    const res = await call(
      "error=access_denied&error_description=Signups+not+allowed+for+this+instance",
    );
    expect(location(res)).toBe("/sign-in?reason=uninvited");
    expect(supabase.rpc).not.toHaveBeenCalled();
  });

  it("reports any other provider error as a failed sign-in", async () => {
    supabase.auth.exchangeCodeForSession.mockResolvedValue({
      error: { code: "validation_failed", message: "invalid auth code" },
    });
    expect(location(await call("error=server_error"))).toBe("/sign-in?reason=oauth");
    expect(supabase.rpc).not.toHaveBeenCalled();
  });

  it("reports a failed code exchange as a failed sign-in", async () => {
    supabase.auth.exchangeCodeForSession.mockResolvedValue({
      error: { code: "bad_code_verifier", message: "invalid flow state" },
    });
    expect(location(await call("code=abc"))).toBe("/sign-in?reason=oauth");
  });

  it("never redirects outside the app", async () => {
    expect(location(await call("code=abc&next=https%3A%2F%2Fevil.example"))).toBe(
      "/mfa/challenge?next=%2Fapp",
    );
  });
});
