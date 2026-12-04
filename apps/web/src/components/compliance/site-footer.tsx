"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { LanguageSelect } from "@/components/language-switcher";
import { openCookieSettings } from "@/lib/consent";

export const FOOTER_NOTICE =
  "Academic prototype. Not for clinical use. Do not enter patient information.";

const LINKS = [
  { href: "/trust/privacy", key: "privacy" },
  { href: "/trust/terms", key: "terms" },
  { href: "/trust/hipaa-notice", key: "hipaaNotice" },
  { href: "/trust/cookies", key: "cookies" },
  { href: "/trust/accessibility", key: "accessibility" },
  { href: "/trust", key: "trustCenter" },
] as const;

/** Every page's footer (SG-25). `sg compliance check` looks for the notice in the layout. */
export function SiteFooter({ notice = FOOTER_NOTICE }: { notice?: string }) {
  const t = useTranslations("footer");
  return (
    <footer className="flex flex-col items-center gap-2 border-t px-4 py-3 text-center text-xs text-muted-foreground">
      <p>{notice}</p>
      <nav aria-label={t("legal")} className="flex flex-wrap justify-center gap-x-4 gap-y-1">
        {LINKS.map((l) => (
          <Link key={l.href} href={l.href} className="underline-offset-4 hover:underline">
            {t(l.key)}
          </Link>
        ))}
        <button
          type="button"
          onClick={openCookieSettings}
          className="underline-offset-4 hover:underline"
        >
          {t("cookieSettings")}
        </button>
        <LanguageSelect />
      </nav>
    </footer>
  );
}
