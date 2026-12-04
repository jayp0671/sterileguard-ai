import type { Metadata } from "next";
import Link from "next/link";
import { getLocale, getTranslations } from "next-intl/server";
import { MachineBanner } from "@/components/legal/legal-body";
import { legalIndex } from "@/lib/legal";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("trust");
  return { title: `${t("title")} · SterileGuard AI` };
}

export default async function TrustIndex() {
  const [t, locale] = await Promise.all([getTranslations("trust"), getLocale()]);
  const pages = legalIndex();
  return (
    <main id="main" className="mx-auto flex w-full max-w-4xl flex-col gap-6 px-4 py-8">
      <header className="flex flex-col gap-2 border-b pb-4">
        <p className="engraved">SterileGuard AI</p>
        <h1 className="text-2xl font-semibold tracking-tight">{t("title")}</h1>
        <p className="max-w-prose text-sm text-muted-foreground">{t("description")}</p>
        {locale === "en" ? null : <MachineBanner text={t("machineTranslation")} />}
      </header>
      <ul className="grid gap-3 sm:grid-cols-2">
        {pages.map((p) => (
          <li key={p.slug}>
            <Link
              href={`/trust/${p.slug}`}
              className="flex min-h-11 flex-col rounded-lg border bg-card p-4 hover:bg-accent"
            >
              <span className="font-medium" lang="en">
                {p.title}
              </span>
              <span className="text-13 text-muted-foreground">
                {t("version", { version: p.version })}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}
