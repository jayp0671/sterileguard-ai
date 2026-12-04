"use client";

import { ApiError } from "@sg/contracts";
import { CalendarClock, Cpu, FlaskConical, PencilLine, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { BurdenBadge } from "@/components/burden-badge";
import { BriefingCard } from "@/components/forecast/briefing-card";
import { ForecastDrivers } from "@/components/forecast/forecast-drivers";
import { HistoryChart } from "@/components/forecast/history-chart";
import { MetricCard } from "@/components/metric-card";
import { StaffTimeline } from "@/components/staff-timeline";
import { EmptyState, ErrorState, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  type ForecastOut,
  useComputeForecast,
  useForecastHistory,
  useNextDayForecast,
} from "@/hooks/use-forecast";
import { type PlanOut, usePlan } from "@/hooks/use-plan";
import { nextWorkday } from "@/lib/plan-fields";
import { useFormats } from "@/lib/use-formats";

export const EDITORS = ["supervisor", "dept_admin"];
const HISTORY_DAYS = 14;

/** Staffing windows of the plan on the 07:00 to 23:00 timeline. */
function timeline(values: PlanOut["values"], clock: (hhmm: string) => string) {
  const n = (v: unknown) => (typeof v === "number" ? v : 0);
  return {
    windows: [
      {
        label: clock("07:00"),
        start: "07:00",
        end: "15:00",
        count: n(values.morning_staff_present),
      },
      { label: clock("11:00"), start: "11:00", end: "19:00", count: n(values.aft_11_staff) },
      { label: clock("13:00"), start: "13:00", end: "21:00", count: n(values.aft_13_staff) },
      { label: clock("15:00"), start: "15:00", end: "23:00", count: n(values.aft_15_staff) },
    ],
    outsideSupport: { count: n(values.outside_support_staff), start: "12:00", end: "20:00" },
    willingToStay: n(values.ot_available_staff),
  };
}

function problem(err: unknown): { detail?: string; requestId?: string } {
  if (err instanceof ApiError) return { detail: err.detail ?? err.title, requestId: err.requestId };
  return { detail: err instanceof Error ? err.message : undefined };
}

export function ForecastHome({
  departmentId,
  roles,
  date = nextWorkday(),
}: {
  departmentId: string | undefined;
  roles: string[];
  date?: string;
}) {
  const t = useTranslations("forecast");
  const { longDate } = useFormats();
  const canCompute = roles.some((r) => EDITORS.includes(r));
  const plan = usePlan(departmentId, date);
  const forecast = useNextDayForecast(departmentId);
  const history = useForecastHistory(departmentId, HISTORY_DAYS);
  const compute = useComputeForecast();
  const run = () => departmentId && compute.mutate({ departmentId, date });

  const f = forecast.data;
  const loading = plan.isPending || forecast.isPending;
  const noPlan = plan.data?.suggested === true;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        eyebrow={t("eyebrow")}
        title={t("title", { date: longDate(date) })}
        description={t("description")}
        actions={
          <>
            {f ? (
              <span className="inline-flex min-h-11 items-center gap-1.5 rounded-md border px-2.5 text-13 text-muted-foreground">
                <Cpu className="size-4" aria-hidden />
                {t("model")} <span className="tabular text-foreground">{f.model_version}</span>
              </span>
            ) : null}
            {canCompute && f ? (
              <Button
                variant="outline"
                className="min-h-11"
                onClick={run}
                disabled={compute.isPending}
              >
                <RefreshCw className={compute.isPending ? "animate-spin" : undefined} aria-hidden />
                {compute.isPending ? t("recomputing") : t("recompute")}
              </Button>
            ) : null}
            <Button asChild variant="ghost" className="min-h-11">
              <Link href="/app/plan">
                <PencilLine aria-hidden />
                {canCompute ? t("editPlan") : t("viewPlan")}
              </Link>
            </Button>
            {canCompute ? (
              <Button asChild variant="ghost" className="min-h-11">
                <Link href="/app/scenarios">
                  <FlaskConical aria-hidden />
                  {t("tryScenarios")}
                </Link>
              </Button>
            ) : null}
          </>
        }
      />

      {compute.isError ? (
        <ErrorState
          title={
            compute.error instanceof ApiError && compute.error.status === 503
              ? t("modelNotLoaded")
              : t("computeFailed")
          }
          {...problem(compute.error)}
          onRetry={run}
        />
      ) : null}

      {loading ? (
        <ForecastSkeleton />
      ) : forecast.isError ? (
        <ErrorState
          title={t("loadFailed")}
          {...problem(forecast.error)}
          onRetry={() => void forecast.refetch()}
        />
      ) : f ? (
        <ForecastBody
          forecast={f}
          plan={plan.data}
          stale={Boolean(
            plan.data?.updated_at && f.created_at && plan.data.updated_at > f.created_at,
          )}
        />
      ) : noPlan ? (
        <EmptyState
          icon={CalendarClock}
          title={t("noPlanTitle")}
          description={t("noPlanDescription")}
          action={
            <Button asChild className="min-h-11">
              <Link href="/app/plan">
                {canCompute ? t("planTomorrow") : t("viewTomorrowsPlan")}
              </Link>
            </Button>
          }
        />
      ) : (
        <EmptyState
          icon={Cpu}
          title={t("planSavedTitle")}
          description={canCompute ? t("planSavedEditor") : t("planSavedViewer")}
          action={
            canCompute ? (
              <Button className="min-h-11" onClick={run} disabled={compute.isPending}>
                {compute.isPending ? t("computing") : t("compute")}
              </Button>
            ) : undefined
          }
        />
      )}

      {history.data && history.data.length > 0 ? (
        <HistoryChart points={history.data} days={HISTORY_DAYS} />
      ) : null}
    </div>
  );
}

function ForecastBody({
  forecast: f,
  plan,
  stale,
}: {
  forecast: ForecastOut;
  plan: PlanOut | undefined;
  stale: boolean;
}) {
  const t = useTranslations("forecast");
  const tc = useTranslations("common");
  const { hours: fmt, clock } = useFormats();
  const probability = f.burden_probs[f.burden_class] ?? 0;
  const provisional = f.thresholds.source.includes("provisional");
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <div className="flex flex-col gap-4">
        <MetricCard
          label={t("estimate")}
          value={f.ot_p50}
          unit={t("overtimeHours")}
          range={[f.ot_p10, f.ot_p90]}
          size="hero"
          footer={
            <div className="flex flex-col gap-3 border-t pt-3">
              <p className="text-sm">
                {t.rich("mostLikely", {
                  p50: fmt(f.ot_p50),
                  p10: fmt(f.ot_p10),
                  p90: fmt(f.ot_p90),
                  n: (chunks) => <span className="tabular font-medium">{chunks}</span>,
                })}
              </p>
              <BurdenBadge category={f.burden_class} probability={probability} />
              {provisional ? (
                <p className="text-13 text-muted-foreground">{t("provisional")}</p>
              ) : null}
              {stale ? <p className="text-13 text-status-warning">{t("stale")}</p> : null}
              <p className="engraved">{tc("modelEstimate")}</p>
            </div>
          }
        />
        <BriefingCard departmentId={f.department_id} forecastId={f.id} />
        {plan && !plan.suggested ? (
          <section aria-labelledby="staffing-heading" className="flex flex-col gap-2">
            <h2 id="staffing-heading" className="engraved">
              {t("plannedStaffing")}
            </h2>
            <StaffTimeline {...timeline(plan.values, clock)} />
          </section>
        ) : null}
      </div>
      <ForecastDrivers drivers={f.drivers ?? []} />
    </div>
  );
}

function ForecastSkeleton() {
  const t = useTranslations("forecast");
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]" aria-busy="true">
      <Skeleton className="h-72" />
      <Skeleton className="h-72" />
      <span className="sr-only">{t("loading")}</span>
    </div>
  );
}
