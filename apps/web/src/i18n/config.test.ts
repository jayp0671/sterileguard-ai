import { describe, expect, it } from "vitest";
import en from "@/messages/en.json";
import es from "@/messages/es.json";
import { fromAcceptLanguage, NATIVE_NAMES, resolveLocale, withFallback } from "./config";

describe("locale resolution", () => {
  it("prefers the cookie, then Accept-Language, then English", () => {
    expect(resolveLocale({ cookie: "es", acceptLanguage: "en-US" })).toBe("es");
    expect(resolveLocale({ cookie: "fr", acceptLanguage: "es-MX,es;q=0.9" })).toBe("es");
    expect(resolveLocale({ acceptLanguage: "fr-FR,de;q=0.5" })).toBe("en");
    expect(resolveLocale({})).toBe("en");
  });

  it("allows the pseudo-locale only outside production", () => {
    expect(resolveLocale({ cookie: "xx", allowPseudo: true })).toBe("xx");
    expect(resolveLocale({ cookie: "xx", allowPseudo: false })).toBe("en");
  });

  it("ranks Accept-Language by q", () => {
    expect(fromAcceptLanguage("en;q=0.4,es;q=0.8")).toBe("es");
    expect(fromAcceptLanguage("es;q=0")).toBeNull();
    expect(fromAcceptLanguage(null)).toBeNull();
  });

  it("names languages in their own language", () => {
    expect(NATIVE_NAMES).toEqual({ en: "English", es: "Español" });
  });
});

describe("messages", () => {
  it("falls back to English for missing keys and drops _meta", () => {
    const merged = withFallback({ a: { b: "B", c: "C" } }, { a: { b: "Be" }, _meta: "x" });
    expect(merged).toEqual({ a: { b: "Be", c: "C" } });
  });

  it("Spanish is marked as an unreviewed machine translation", () => {
    expect(es._meta.machine_translated).toBe(true);
    expect(es._meta.reviewed).toBe(false);
    expect(es._meta.note).toMatch(/needs human review/);
  });

  it("Spanish covers every English namespace", () => {
    expect(Object.keys(es).filter((k) => k !== "_meta")).toEqual(Object.keys(en));
  });
});
