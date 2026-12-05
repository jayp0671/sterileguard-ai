"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { useFormats } from "@/lib/use-formats";
import { checkStatus, type ServiceState, type StatusResult } from "./check";

const DOT: Record<ServiceState | "checking", string> = {
  up: "bg-emerald-600",
  degraded: "bg-amber-500",
  down: "bg-red-600",
  checking: "bg-muted-foreground animate-pulse",
};

export function StatusChecks({ apiUrl }: { apiUrl: string }) {
  const t = useTranslations("status");
  const formats = useFormats();
  const [result, setResult] = useState<StatusResult | null>(null);
  const [busy, setBusy] = useState(true);

  const run = useCallback(async () => {
    setBusy(true);
    setResult(await checkStatus((url, init) => fetch(url, init), apiUrl));
    setBusy(false);
  }, [apiUrl]);

  useEffect(() => {
    void run();
  }, [run]);

  const rows: { key: "web" | "api" | "database" | "model"; state: ServiceState | "checking" }[] = [
    { key: "web", state: "up" },
    { key: "api", state: busy || !result ? "checking" : result.api },
    { key: "database", state: busy || !result ? "checking" : result.database },
    { key: "model", state: busy || !result ? "checking" : result.model },
  ];

  return (
    <section aria-labelledby="status-heading" className="flex flex-col gap-4">
      <h2 id="status-heading" className="sr-only">
        {t("services")}
      </h2>
      <ul className="divide-y rounded-lg border" aria-live="polite" aria-busy={busy}>
        {rows.map((row) => (
          <li key={row.key} className="flex items-center justify-between gap-4 px-4 py-3">
            <span>{t(`service.${row.key}`)}</span>
            <span className="flex items-center gap-2 text-sm">
              <span className={`size-2.5 rounded-full ${DOT[row.state]}`} aria-hidden />
              {t(`state.${row.state}`)}
            </span>
          </li>
        ))}
      </ul>
      {busy ? <p className="text-sm text-muted-foreground">{t("waking")}</p> : null}
      {result && !busy ? (
        <p className="text-sm text-muted-foreground">
          {t("checkedAt", { time: formats.dateTime(result.checkedAt) })}
          {result.modelVersion ? ` · ${t("modelVersion", { version: result.modelVersion })}` : ""}
        </p>
      ) : null}
      <div>
        <Button className="min-h-11" onClick={() => void run()} disabled={busy}>
          {t("refresh")}
        </Button>
      </div>
    </section>
  );
}
