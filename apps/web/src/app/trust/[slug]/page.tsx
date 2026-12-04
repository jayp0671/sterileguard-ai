import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { getFormatter, getLocale, getTranslations } from "next-intl/server";
import { LegalBody, MachineBanner } from "@/components/legal/legal-body";
import { LEGAL_ORDER, legalIndex, readLegal } from "@/lib/legal";

export const dynamicParams = false;

export function generateStaticParams() {
  return LEGAL_ORDER.map((slug) => ({ slug }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  const page = readLegal((await params).slug);
  const t = await getTranslations("trust");
  return { title: page ? `${page.meta.title} · SterileGuard AI` : t("title") };
}

export default async function LegalPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const page = readLegal(slug);
  if (!page) notFound();
  const [t, format, locale] = await Promise.all([
    getTranslations("trust"),
    getFormatter(),
    getLocale(),
  ]);
  const updated = format.dateTime(new Date(`${page.meta.effective_date}T12:00:00Z`), {
    dateStyle: "long",
    timeZone: "UTC",
  });
  const toc = page.blocks.flatMap((b) => (b.t === "h2" ? [b] : []));
  const others = legalIndex();
  return (
    <main
      id="main"
      className="mx-auto grid w-full max-w-6xl gap-8 px-4 py-8 lg:grid-cols-[14rem_minmax(0,1fr)]"
    >
      <nav aria-label={t("title")} className="flex flex-col gap-1 text-sm">
        <Link href="/trust" className="engraved mb-2">
          {t("title")}
        </Link>
        {others.map((o) => (
          <Link
            key={o.slug}
            href={`/trust/${o.slug}`}
            lang="en"
            aria-current={o.slug === slug ? "page" : undefined}
            className={
              o.slug === slug
                ? "rounded-md bg-accent px-2 py-1.5 font-medium"
                : "rounded-md px-2 py-1.5 hover:bg-accent"
            }
          >
            {o.title}
          </Link>
        ))}
      </nav>
      <article className="flex flex-col gap-4">
        <header className="flex flex-col gap-2 border-b pb-4">
          <p className="engraved">{t("title")}</p>
          <h1 lang="en" className="text-2xl font-semibold tracking-tight">
            {page.meta.title}
          </h1>
          <p className="text-13 text-muted-foreground">
            {t("updated", { date: updated, version: page.meta.version })}
          </p>
          <p className="rounded-md border border-status-info-border bg-status-info-bg px-3 py-2 text-13 text-status-info">
            {t("template")}
          </p>
          {locale === "en" ? null : <MachineBanner text={t("machineTranslation")} />}
        </header>
        {toc.length > 2 ? (
          <nav aria-label={t("onThisPage")} className="text-sm">
            <p className="engraved mb-1">{t("onThisPage")}</p>
            <ul lang="en" className="flex flex-wrap gap-x-4 gap-y-1">
              {toc.map((h) => (
                <li key={h.id}>
                  <a href={`#${h.id}`} className="underline underline-offset-4">
                    {h.text}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
        ) : null}
        <LegalBody blocks={page.blocks} />
      </article>
    </main>
  );
}
