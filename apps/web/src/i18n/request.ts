import { cookies, headers } from "next/headers";
import { getRequestConfig } from "next-intl/server";
import en from "@/messages/en.json";
import { LOCALE_COOKIE, PSEUDO_LOCALE, resolveLocale, TIME_ZONE, withFallback } from "./config";

type Tree = Parameters<typeof withFallback>[0];

// SG-27: profile (synced into the cookie), then cookie, then Accept-Language (ADR-0014).
export default getRequestConfig(async () => {
  const [jar, hdrs] = await Promise.all([cookies(), headers()]);
  const locale = resolveLocale({
    cookie: jar.get(LOCALE_COOKIE)?.value,
    acceptLanguage: hdrs.get("accept-language"),
    allowPseudo: process.env.NEXT_PUBLIC_APP_ENV !== "production",
  });
  if (locale === "en") return { locale, messages: en, timeZone: TIME_ZONE };
  const loaded = (await import(`../messages/${locale}.json`).catch(() => ({ default: {} })))
    .default as Tree;
  return {
    // The pseudo-locale renders as English for Intl formatting.
    locale: locale === PSEUDO_LOCALE ? "en" : locale,
    messages: withFallback(en as unknown as Tree, loaded),
    timeZone: TIME_ZONE,
  };
});
