"use client";

import type { components } from "@sg/contracts";
import { useQuery } from "@tanstack/react-query";
import { Info, Sparkles } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { accessToken } from "@/hooks/use-me";
import { api } from "@/lib/api";

export type BriefingOut = components["schemas"]["BriefingOut"];

export type BriefingLocale = "en" | "es";

/** The UI locale as a briefing language (the pseudo-locale and anything else read English). */
export function briefingLocale(locale: string): BriefingLocale {
  return locale === "es" ? "es" : "en";
}

export function useBriefing(departmentId: string, forecastId: string, locale: BriefingLocale) {
  return useQuery({
    queryKey: ["briefing", departmentId, forecastId, locale],
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
    queryFn: async (): Promise<BriefingOut> => {
      const { data } = await api(accessToken).POST("/v1/agents/briefing", {
        body: { department_id: departmentId, forecast_id: forecastId, locale },
      });
      if (!data) throw new Error("empty briefing");
      return data;
    },
  });
}

/** The evening briefing (SG-23). Labeled "AI-generated summary" only when the LLM wrote it. */
export function BriefingCard({
  departmentId,
  forecastId,
}: {
  departmentId: string;
  forecastId: string;
}) {
  const t = useTranslations("briefing");
  const locale = briefingLocale(useLocale());
  const q = useBriefing(departmentId, forecastId, locale);
  if (q.isPending) return <Skeleton className="h-28" role="status" aria-label={t("loading")} />;
  if (q.isError || !q.data) return null; // the page works without it
  return <BriefingView briefing={q.data} />;
}

export function BriefingView({ briefing }: { briefing: BriefingOut }) {
  const t = useTranslations("briefing");
  const ai = briefing.source === "llm";
  return (
    <section
      aria-labelledby="briefing-heading"
      className="flex flex-col gap-2 rounded-lg border bg-card p-4"
    >
      <div className="flex items-center gap-2">
        {ai ? <Sparkles className="size-4 text-muted-foreground" aria-hidden /> : null}
        <h2 id="briefing-heading" className="engraved">
          {ai ? t("aiLabel") : t("templateLabel")}
        </h2>
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger asChild>
              <button
                type="button"
                className="ms-auto inline-flex size-8 items-center justify-center rounded-md hover:bg-accent"
                aria-label={t("whatAi")}
              >
                <Info className="size-4" aria-hidden />
              </button>
            </TooltipTrigger>
            <TooltipContent className="max-w-xs">
              {ai ? briefing.ai_note : t("templateNote")}
            </TooltipContent>
          </Tooltip>
        </TooltipProvider>
      </div>
      <p className="text-sm leading-relaxed">{briefing.text}</p>
      <p className="engraved">{briefing.disclaimer}</p>
    </section>
  );
}
