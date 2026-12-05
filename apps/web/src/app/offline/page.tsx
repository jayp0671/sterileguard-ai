import { CloudOff } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { RetryButton } from "./retry-button";

/**
 * Offline fallback (SG-32 Part B). The service worker precaches this page and shows it when a
 * page cannot be loaded. It holds no department data.
 */
export default async function OfflinePage() {
  const t = await getTranslations("offline");
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 px-4 py-16">
      <CloudOff className="size-8 text-muted-foreground" aria-hidden />
      <h1 className="text-2xl font-semibold">{t("title")}</h1>
      <p className="text-muted-foreground">{t("body")}</p>
      <p className="text-sm text-muted-foreground">{t("drafts")}</p>
      <div>
        <RetryButton label={t("retry")} />
      </div>
    </main>
  );
}
