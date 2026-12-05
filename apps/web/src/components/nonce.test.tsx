import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { NonceProvider, useNonce } from "@/components/nonce";

function Show() {
  return <span>{useNonce() ?? "none"}</span>;
}

describe("NonceProvider", () => {
  it("hands the request nonce to client components", () => {
    render(
      <NonceProvider nonce="abc123">
        <Show />
      </NonceProvider>,
    );
    expect(screen.getByText("abc123")).toBeTruthy();
  });

  it("is undefined outside the provider", () => {
    render(<Show />);
    expect(screen.getByText("none")).toBeTruthy();
  });
});
