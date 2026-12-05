import { describe, expect, it } from "vitest";
import { z } from "@/lib/zod";

describe("@/lib/zod", () => {
  it("turns off Zod's Function() JIT so the CSP needs no 'unsafe-eval'", () => {
    expect(z.config().jitless).toBe(true);
    expect(z.object({ a: z.number() }).parse({ a: 1 })).toEqual({ a: 1 });
  });
});
