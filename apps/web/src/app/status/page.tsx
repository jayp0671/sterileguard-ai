import { getTranslations } from "next-intl/server";
import { env } from "@/lib/env";
import { StatusChecks } from "./status-checks";

/**
 * Public status page (plan §17.3, SG-34). The browser asks the API's /health and /ready
 * directly, so the page itself never waits on a sleeping free-tier API and holds no department
 * data: only up/down, the model version and the time of the check.
 */
export default async function StatusPage() {
  const t = await getTranslations("status");
  return (
    <main className="mx-auto flex min-h-dvh max-w-xl flex-col gap-6 px-4 py-16">
      <header className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <p className="text-muted-foreground">{t("body")}</p>
      </header>
      <StatusChecks apiUrl={env.apiUrl} />
      <p className="text-sm text-muted-foreground">{t("note")}</p>
    </main>
  );
}
