import { renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { Providers } from "@/test/render";
import { useFeatureName } from "./model-performance";

describe("useFeatureName", () => {
  it("names model features in words", () => {
    const wrapper = ({ children }: { children: ReactNode }) => <Providers>{children}</Providers>;
    const { result } = renderHook(() => useFeatureName(), { wrapper });
    const name = result.current;
    expect(name("is_friday")).toBe("Friday");
    expect(name("regular_patients")).toBe("Regular patients");
    expect(name("aft_15_staff__missing")).toBe("3:00 PM start (not entered)");
    expect(name("something_new")).toBe("something new");
  });
});
