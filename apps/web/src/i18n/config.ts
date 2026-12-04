/**
 * Locales (SG-27, plan §6.4). English is the source; Spanish is machine translated and marked
 * "draft, needs human review" until a Spanish speaker checks it (src/messages/es.json _meta).
 * `xx` is the pseudo-locale for layout checks, outside production only (`sg i18n pseudo`).
 *
 * Resolution order (ADR-0014): the user's profile (synced into the cookie after sign-in),
 * then the NEXT_LOCALE cookie, then Accept-Language, then English. No URL prefix.
 */

export const LOCALES = ["en", "es"] as const;
export type Locale = (typeof LOCALES)[number];
export const DEFAULT_LOCALE: Locale = "en";
export const PSEUDO_LOCALE = "xx";
export const LOCALE_COOKIE = "NEXT_LOCALE";
/** Dates and times show in the department's time zone on every device (plan §6.4). */
export const TIME_ZONE = "America/New_York";
export const LOCALE_COOKIE_MAX_AGE_S = 365 * 24 * 3600;

/** Shown in the switcher in each language's own name. */
export const NATIVE_NAMES: Record<Locale, string> = { en: "English", es: "Español" };

export function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && (LOCALES as readonly string[]).includes(value);
}

/** Best match from an Accept-Language header ("es-MX,es;q=0.9,en;q=0.8" -> "es"). */
export function fromAcceptLanguage(header: string | null | undefined): Locale | null {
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
    const base = tag.split("-")[0];
    if (isLocale(base)) return base;
  }
  return null;
}

export function resolveLocale(input: {
  cookie?: string | null;
  acceptLanguage?: string | null;
  allowPseudo?: boolean;
}): Locale | typeof PSEUDO_LOCALE {
  if (input.allowPseudo && input.cookie === PSEUDO_LOCALE) return PSEUDO_LOCALE;
  if (isLocale(input.cookie)) return input.cookie;
  return fromAcceptLanguage(input.acceptLanguage) ?? DEFAULT_LOCALE;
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
