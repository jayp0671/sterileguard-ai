"use client";

import { createContext, type ReactNode, useContext } from "react";

/**
 * SG-28 (ADR-0013): the per-request CSP nonce from the proxy, read once in the root layout.
 * Client components that add scripts (Turnstile) pass it on so the policy can be enforced.
 */
const NonceContext = createContext<string | undefined>(undefined);

export function NonceProvider({ nonce, children }: { nonce?: string; children: ReactNode }) {
  return <NonceContext.Provider value={nonce}>{children}</NonceContext.Provider>;
}

export function useNonce(): string | undefined {
  return useContext(NonceContext);
}
