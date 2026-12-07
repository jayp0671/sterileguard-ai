/**
 * Locales (SG-27, SG-32 Part A; plan §6.4). English is the source. Every other language is a
 * machine-translated draft until a speaker reviews it (`_meta.reviewed` in its message file);
 * drafts marked `_meta.partial` show English for keys not translated yet (ADR-0019).
 * `xx` is the pseudo-locale for layout checks, outside production only (`sg i18n pseudo`).
 *
 * Resolution order (ADR-0014): the user's profile (synced into the cookie after sign-in),
 * then the NEXT_LOCALE cookie, then Accept-Language, then English. No URL prefix.
 */

export const LOCALES = [
  "en",
  "es",
  "pt",
  "ht",
  "fr",
  "zh-CN",
  "hi",
  "gu",
  "tl",
  "vi",
  "ko",
  "ar",
  "pl",
  "ru",
] as const;
export type Locale = (typeof LOCALES)[number];

/**
 * Languages offered in the app (Jay, 2026-12-06, ADR-0019 update). The other 12 message files
 * cover about 7% of the screens and showed mostly English, so they are switched off for the
 * Dec 10 demo. Their files stay; add a locale back here once its file is complete.
 * A cookie, profile or Accept-Language for a switched-off language resolves to English.
 */
export const ENABLED_LOCALES: readonly Locale[] = ["en", "es"];
export const DEFAULT_LOCALE: Locale = "en";
export const PSEUDO_LOCALE = "xx";
export const LOCALE_COOKIE = "NEXT_LOCALE";
/** Dates and times show in the department's time zone on every device (plan §6.4). */
export const TIME_ZONE = "America/New_York";
export const LOCALE_COOKIE_MAX_AGE_S = 365 * 24 * 3600;

/** Shown in the switcher in each language's own name. */
export const NATIVE_NAMES: Record<Locale, string> = {
  en: "English",
  es: "Español",
  pt: "Português",
  ht: "Kreyòl ayisyen",
  fr: "Français",
  "zh-CN": "简体中文",
  hi: "हिन्दी",
  gu: "ગુજરાતી",
  tl: "Tagalog",
  vi: "Tiếng Việt",
  ko: "한국어",
  ar: "العربية",
  pl: "Polski",
  ru: "Русский",
};

/** Languages a person has reviewed; the rest are listed under "Machine translated". */
export const REVIEWED_LOCALES: readonly Locale[] = ["en"];

/** Right-to-left scripts: the root element gets dir="rtl" and logical CSS flips the layout. */
export const RTL_LOCALES: readonly string[] = ["ar"];

export function directionOf(locale: string): "rtl" | "ltr" {
  return RTL_LOCALES.includes(locale) ? "rtl" : "ltr";
}

export function isReviewed(locale: Locale): boolean {
  return REVIEWED_LOCALES.includes(locale);
}

/** The switcher's two groups: reviewed languages, then machine-translated drafts. */
export const LOCALE_GROUPS = {
  reviewed: ENABLED_LOCALES.filter((l) => REVIEWED_LOCALES.includes(l)),
  machine: ENABLED_LOCALES.filter((l) => !REVIEWED_LOCALES.includes(l)),
} as const;

export function isLocale(
  value: unknown,
  among: readonly Locale[] = ENABLED_LOCALES,
): value is Locale {
  return typeof value === "string" && (among as readonly string[]).includes(value);
}

/** Best match from an Accept-Language header ("es-MX,es;q=0.9,en;q=0.8" -> "es"). */
export function fromAcceptLanguage(
  header: string | null | undefined,
  among: readonly Locale[] = ENABLED_LOCALES,
): Locale | null {
  if (!header) return null;
  const ranked = header
    .split(",")
    .map((part) => {
      const [tag = "", ...params] = part.trim().split(";");
      const q = params.find((p) => p.trim().startsWith("q="));
      return { tag: tag.toLowerCase(), q: q ? Number(q.trim().slice(2)) : 1 };
    })
    .filter((x) => x.tag && Number.isFinite(x.q) && x.q > 0)
    .sort((a, b) => b.q - a.q);
  for (const { tag } of ranked) {
    const exact = among.find((l) => l.toLowerCase() === tag);
    if (exact) return exact;
    const base = tag.split("-")[0];
    if (base === "zh" && among.includes("zh-CN")) return "zh-CN";
    if (isLocale(base, among)) return base;
  }
  return null;
}

export function resolveLocale(input: {
  cookie?: string | null;
  acceptLanguage?: string | null;
  allowPseudo?: boolean;
  among?: readonly Locale[];
}): Locale | typeof PSEUDO_LOCALE {
  const among = input.among ?? ENABLED_LOCALES;
  if (input.allowPseudo && input.cookie === PSEUDO_LOCALE) return PSEUDO_LOCALE;
  if (isLocale(input.cookie, among)) return input.cookie;
  return fromAcceptLanguage(input.acceptLanguage, among) ?? DEFAULT_LOCALE;
}

type Tree = { [key: string]: string | Tree };

/** Missing keys fall back to English; `_meta` never reaches the app. */
export function withFallback(base: Tree, overlay: Tree): Tree {
  const out: Tree = {};
  for (const [key, value] of Object.entries(base)) {
    const o = overlay[key];
    if (typeof value === "object") {
      out[key] = withFallback(value, typeof o === "object" ? o : {});
    } else {
      out[key] = typeof o === "string" ? o : value;
    }
  }
  return out;
}
