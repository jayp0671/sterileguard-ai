"use client";

import { useRouter } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useId, useRef, useTransition } from "react";
import {
  directionOf,
  isLocale,
  LOCALE_COOKIE,
  LOCALE_COOKIE_MAX_AGE_S,
  LOCALE_GROUPS,
  type Locale,
  NATIVE_NAMES,
} from "@/i18n/config";
import { createClient } from "@/lib/supabase/client";

export function writeLocaleCookie(locale: string): void {
  document.cookie = `${LOCALE_COOKIE}=${locale}; path=/; max-age=${LOCALE_COOKIE_MAX_AGE_S}; samesite=lax`;
}

// A language picked on this page wins over a profile that loads afterwards.
let chosenOnThisPage: string | null = null;
/** Tests only. */
export function forgetLocaleChoice(): void {
  chosenOnThisPage = null;
}

/** Change the language: cookie now, profile too when signed in, then re-render on the server. */
export function useSwitchLocale(userId?: string) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const switchTo = useCallback(
    (locale: Locale) => {
      chosenOnThisPage = locale;
      writeLocaleCookie(locale);
      start(async () => {
        const supabase = createClient();
        // The footer picker does not know the user: a signed-in session saves to the profile
        // too, or the next page load would bring the profile's language back.
        const id = userId ?? (await supabase.auth.getSession()).data.session?.user.id;
        if (id) {
          // RLS lets users update only their own profile row (0001_tenancy).
          await supabase.from("profiles").update({ locale }).eq("user_id", id);
        }
        router.refresh();
      });
    },
    [router, userId],
  );
  return { switchTo, pending };
}

/**
 * Profile first (SG-27 resolution order): after sign-in, if the saved profile language differs
 * from the cookie, adopt the profile's and re-render once. Only once per profile value: a switch
 * made afterwards (footer or account menu) must not be undone by a profile that is still loading
 * or was read before the switch.
 */
export function useLocaleFromProfile(profileLocale: string | undefined) {
  const current = useLocale();
  const router = useRouter();
  const adopted = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (!isLocale(profileLocale) || chosenOnThisPage || adopted.current === profileLocale) return;
    adopted.current = profileLocale;
    if (profileLocale === current) return;
    writeLocaleCookie(profileLocale);
    router.refresh();
  }, [profileLocale, current, router]);
}

/** Native-name language picker for public pages (footer). */
export function LanguageSelect({ className }: { className?: string }) {
  const t = useTranslations("language");
  const locale = useLocale();
  const id = useId();
  const { switchTo, pending } = useSwitchLocale();
  return (
    <span className={className}>
      <label htmlFor={id} className="sr-only">
        {t("label")}
      </label>
      <select
        id={id}
        value={isLocale(locale) ? locale : "en"}
        disabled={pending}
        onChange={(e) => {
          const next = e.target.value;
          if (isLocale(next)) switchTo(next);
        }}
        className="min-h-8 rounded-md border bg-background px-2 text-xs"
      >
        <LocaleOptions />
      </select>
    </span>
  );
}

/**
 * <option>s in two groups, each language in its own name (SG-32 Part A): reviewed first, then
 * machine-translated drafts under their own heading.
 */
export function LocaleOptions() {
  const t = useTranslations("language");
  const option = (l: Locale) => (
    <option key={l} value={l} lang={l} dir={directionOf(l)}>
      {NATIVE_NAMES[l]}
    </option>
  );
  return (
    <>
      {LOCALE_GROUPS.reviewed.map(option)}
      <optgroup label={t("machineTranslated")}>{LOCALE_GROUPS.machine.map(option)}</optgroup>
    </>
  );
}
