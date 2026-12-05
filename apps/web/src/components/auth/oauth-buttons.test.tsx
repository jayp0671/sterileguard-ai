import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Providers } from "@/test/render";

const signInWithOAuth = vi.fn();
vi.mock("@/lib/supabase/client", () => ({ createClient: () => ({ auth: { signInWithOAuth } }) }));
vi.mock("@/lib/auth/audit", () => ({ postAuthEvent: vi.fn() }));

const { OAuthButtons } = await import("./oauth-buttons");

const wrapper = ({ children }: { children: ReactNode }) => <Providers>{children}</Providers>;

beforeEach(() => {
  signInWithOAuth.mockReset();
  signInWithOAuth.mockResolvedValue({ data: {}, error: null });
});

describe("OAuthButtons", () => {
  it("shows nothing until a provider is configured", () => {
    const { container } = render(<OAuthButtons next="/app" providersEnv="" />, { wrapper });
    expect(container).toBeEmptyDOMElement();
  });

  it("starts Microsoft sign-in with the callback, next and the email scope", async () => {
    render(<OAuthButtons next="/app/plan" providersEnv="azure,google" />, { wrapper });
    expect(screen.getByRole("button", { name: "Continue with Google" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Continue with Microsoft" }));
    await waitFor(() => expect(signInWithOAuth).toHaveBeenCalledTimes(1));
    const arg = signInWithOAuth.mock.calls[0]?.[0];
    expect(arg.provider).toBe("azure");
    expect(arg.options.redirectTo).toBe(
      `${window.location.origin}/auth/callback?next=%2Fapp%2Fplan`,
    );
    expect(arg.options.scopes).toContain("email");
  });

  it("says so when the provider cannot be reached", async () => {
    signInWithOAuth.mockResolvedValue({ data: {}, error: { message: "provider is not enabled" } });
    render(<OAuthButtons next="/app" providersEnv="google" />, { wrapper });
    fireEvent.click(screen.getByRole("button", { name: "Continue with Google" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/did not finish/);
  });
});
