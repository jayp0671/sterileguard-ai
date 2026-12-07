import { describe, expect, it } from "vitest";
import en from "@/messages/en.json";
import es from "@/messages/es.json";
import {
  directionOf,
  ENABLED_LOCALES,
  fromAcceptLanguage,
  isLocale,
  LOCALE_GROUPS,
  LOCALES,
  NATIVE_NAMES,
  resolveLocale,
  withFallback,
} from "./config";

describe("locale resolution", () => {
  it("prefers the cookie, then Accept-Language, then English", () => {
    expect(resolveLocale({ cookie: "es", acceptLanguage: "en-US" })).toBe("es");
    // SG-32 added French; German stays unsupported, so it still falls through.
    expect(resolveLocale({ cookie: "de", acceptLanguage: "es-MX,es;q=0.9" })).toBe("es");
    expect(resolveLocale({ acceptLanguage: "de-DE,it;q=0.5" })).toBe("en");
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

  it("matches region tags and Chinese to zh-CN", () => {
    // Matching across every language file; the app offers only ENABLED_LOCALES (next test).
    expect(fromAcceptLanguage("pt-BR,pt;q=0.9", LOCALES)).toBe("pt");
    expect(fromAcceptLanguage("zh-TW,zh;q=0.8", LOCALES)).toBe("zh-CN");
    expect(fromAcceptLanguage("zh-cn", LOCALES)).toBe("zh-CN");
    expect(resolveLocale({ cookie: "zh-CN", among: LOCALES })).toBe("zh-CN");
  });

  it("offers only English and Spanish; switched-off languages fall back to English", () => {
    expect(ENABLED_LOCALES).toEqual(["en", "es"]);
    expect(LOCALE_GROUPS.reviewed).toEqual(["en"]);
    expect(LOCALE_GROUPS.machine).toEqual(["es"]);
    expect(isLocale("fr")).toBe(false);
    expect(resolveLocale({ cookie: "fr" })).toBe("en");
    expect(resolveLocale({ cookie: "ar", acceptLanguage: "es-MX" })).toBe("es");
    expect(fromAcceptLanguage("pt-BR,pt;q=0.9")).toBeNull();
    expect(fromAcceptLanguage("zh-TW")).toBeNull();
  });

  it("names languages in their own language", () => {
    expect(Object.keys(NATIVE_NAMES)).toEqual([...LOCALES]);
    expect(NATIVE_NAMES.es).toBe("Español");
    expect(NATIVE_NAMES.ar).toBe("العربية");
  });

  it("only Arabic is right to left", () => {
    expect(LOCALES.filter((l) => directionOf(l) === "rtl")).toEqual(["ar"]);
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

  it("every new language is an unreviewed machine draft", async () => {
    for (const locale of LOCALES.filter((l) => l !== "en" && l !== "es")) {
      const file = (await import(`@/messages/${locale}.json`)).default as {
        _meta: { machine_translated: boolean; reviewed: boolean; partial: boolean };
        common: { modelEstimate: string };
      };
      expect(file._meta.machine_translated, locale).toBe(true);
      expect(file._meta.reviewed, locale).toBe(false);
      expect(file.common.modelEstimate, locale).toBeTruthy();
    }
  });

  it("Spanish covers every English namespace", () => {
    expect(Object.keys(es).filter((k) => k !== "_meta")).toEqual(Object.keys(en));
  });
});
