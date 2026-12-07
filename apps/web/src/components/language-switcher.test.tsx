import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useLocaleFromProfile } from "./language-switcher";

const refresh = vi.fn();
let current = "en";
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: vi.fn() }) }));
vi.mock("next-intl", () => ({ useLocale: () => current }));

beforeEach(() => {
  refresh.mockReset();
  current = "en";
  document.cookie = "NEXT_LOCALE=; max-age=0; path=/";
});

describe("useLocaleFromProfile", () => {
  it("adopts the profile language once after sign-in", () => {
    renderHook(() => useLocaleFromProfile("es"));
    expect(document.cookie).toContain("NEXT_LOCALE=es");
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it("does not undo a switch made after the profile was read", () => {
    const { rerender } = renderHook(() => useLocaleFromProfile("en"));
    expect(refresh).not.toHaveBeenCalled();
    // The person picks Español; the profile query still says "en".
    current = "es";
    document.cookie = "NEXT_LOCALE=es; path=/";
    rerender();
    expect(document.cookie).toContain("NEXT_LOCALE=es");
    expect(refresh).not.toHaveBeenCalled();
  });
});
