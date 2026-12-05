import { describe, expect, it } from "vitest";
import { callbackUrl, enabledProviders, oauthOutcome, providerScopes } from "./oauth";

describe("enabledProviders", () => {
  it("is empty until providers are configured", () => {
    expect(enabledProviders(undefined)).toEqual([]);
    expect(enabledProviders("")).toEqual([]);
  });

  it("keeps known providers in a fixed order and ignores the rest", () => {
    expect(enabledProviders(" Google , azure,github")).toEqual(["azure", "google"]);
  });
});

describe("oauth helpers", () => {
  it("asks Microsoft for the email scope", () => {
    expect(providerScopes("azure")).toContain("email");
    expect(providerScopes("google")).toBeUndefined();
  });

  it("builds the callback URL with next", () => {
    expect(callbackUrl("https://app.example.test", "/app/plan")).toBe(
      "https://app.example.test/auth/callback?next=%2Fapp%2Fplan",
    );
  });

  it("maps a sign-up refusal to uninvited and anything else to oauth", () => {
    expect(
      oauthOutcome({
        error: "access_denied",
        description: "Signups not allowed for this instance",
      }),
    ).toBe("uninvited");
    expect(oauthOutcome({ error: "signup_disabled", description: null })).toBe("uninvited");
    expect(oauthOutcome({ error: "server_error", description: "oops" })).toBe("oauth");
    expect(oauthOutcome({ error: null, description: null })).toBe("oauth");
  });
});
