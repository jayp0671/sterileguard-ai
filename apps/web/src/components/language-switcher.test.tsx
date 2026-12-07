import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { forgetLocaleChoice, useLocaleFromProfile, useSwitchLocale } from "./language-switcher";

const update = vi.fn();
vi.mock("@/lib/supabase/client", () => ({
  createClient: () => ({
    auth: { getSession: async () => ({ data: { session: { user: { id: "u-1" } } } }) },
    from: () => ({
      update: (row: unknown) => ({ eq: (_c: string, id: string) => update(row, id) }),
    }),
  }),
}));

const refresh = vi.fn();
let current = "en";
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: vi.fn() }) }));
vi.mock("next-intl", () => ({ useLocale: () => current }));

beforeEach(() => {
  refresh.mockReset();
  update.mockReset();
  forgetLocaleChoice();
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

  it("saves a footer switch to the profile and keeps it when the profile loads later", async () => {
    const { result } = renderHook(() => useSwitchLocale());
    await act(async () => result.current.switchTo("es"));
    await vi.waitFor(() => expect(update).toHaveBeenCalledWith({ locale: "es" }, "u-1"));
    current = "es";
    // The profile query answers with the old language after the switch.
    renderHook(() => useLocaleFromProfile("en"));
    expect(document.cookie).toContain("NEXT_LOCALE=es");
  });
});
