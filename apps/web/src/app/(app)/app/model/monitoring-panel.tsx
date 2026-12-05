"use client";

import type { components } from "@sg/contracts";
import { useTranslations } from "next-intl";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ChartFrame } from "@/components/chart-frame";
import { type Status, StatusPill } from "@/components/status";
import { useFormats } from "@/lib/use-formats";

export type Monitoring = components["schemas"]["Monitoring"];
type Check = components["schemas"]["MonitoringCheck"];

const AXIS = { fontSize: 12, fill: "var(--muted-foreground)" };
const TIP = {
  background: "var(--popover)",
  border: "1px solid var(--border)",
  borderRadius: 8,
  fontSize: 13,
};
const PILL: Record<Check["status"], Status> = {
  ok: "good",
  drift: "warning",
  degraded: "critical",
};

/** Banner shown at the top of the page while the latest check of an active model is not ok. */
export function MonitoringBanner({ monitoring }: { monitoring: Monitoring }) {
  const t = useTranslations("model.monitoring");
  const latest = monitoring.latest;
  if (!monitoring.active_alert || !latest) return null;
  return (
    <div
      role="status"
      className="flex flex-col gap-1 rounded-lg border border-status-warning-border bg-status-warning-bg p-4 text-status-warning"
    >
      <p className="font-medium">
        {latest.status === "degraded" ? t("bannerDegraded") : t("bannerDrift")}
      </p>
      <p className="text-sm">{t("bannerBody")}</p>
    </div>
  );
}

/** Monitoring panel (SG-33): latest status, PSI per input, rolling real MAE history. */
export function MonitoringPanel({ monitoring }: { monitoring: Monitoring }) {
  const t = useTranslations("model.monitoring");
  const { hours, shortDate, dateTime } = useFormats();
  const latest = monitoring.latest;
  const threshold = monitoring.psi_threshold;
  if (!latest) {
    return (
      <section aria-labelledby="monitoring" className="rounded-lg border bg-card p-4">
        <h2 id="monitoring" className="engraved">
          {t("title")}
        </h2>
        <p className="mt-2 text-sm text-muted-foreground">{t("none")}</p>
      </section>
    );
  }
  const psi = Object.entries(latest.psi ?? {}).map(([feature, value]) => ({
    feature,
    label: t.has(`feature.${feature}`) ? t(`feature.${feature}`) : feature,
    value,
  }));
  const history = [...monitoring.history]
    .filter((c) => c.model_version === latest.model_version)
    .reverse()
    .map((c) => ({ ...c, label: shortDate(c.computed_at.slice(0, 10)) }));
  const fmt = (v: number | null | undefined) => (v === null || v === undefined ? "—" : hours(v, 2));
  return (
    <section aria-labelledby="monitoring" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <h2 id="monitoring" className="engraved">
          {t("title")}
        </h2>
        <StatusPill status={PILL[latest.status]} label={t(`status.${latest.status}`)} />
        <span className="text-13 text-muted-foreground">
          {t("checked", { when: dateTime(latest.computed_at), version: latest.model_version })}
        </span>
      </div>
      {latest.reasons.length + latest.notes.length > 0 ? (
        <ul className="list-disc ps-5 text-sm">
          {latest.reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
          {latest.notes.map((n) => (
            <li key={n} className="text-muted-foreground">
              {n}
            </li>
          ))}
        </ul>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-2">
        <ChartFrame
          title={t("psiTitle")}
          description={t("psiDescription", { threshold })}
          columns={[t("input"), t("psi"), t("drifted")]}
          rows={psi.map((p) => [
            p.label,
            p.value.toFixed(3),
            p.value > threshold ? t("yes") : t("no"),
          ])}
        >
          {psi.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("psiEmpty")}</p>
          ) : (
            <div className="h-64" aria-hidden>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  accessibilityLayer={false}
                  data={psi}
                  layout="vertical"
                  margin={{ top: 8, right: 16, bottom: 0, left: 8 }}
                >
                  <CartesianGrid stroke="var(--border)" strokeDasharray="2 4" horizontal={false} />
                  <XAxis type="number" tick={AXIS} tickLine={false} />
                  <YAxis type="category" dataKey="label" tick={AXIS} width={140} tickLine={false} />
                  <Tooltip contentStyle={TIP} />
                  <ReferenceLine
                    x={threshold}
                    stroke="var(--status-warning)"
                    strokeDasharray="4 4"
                  />
                  <Bar dataKey="value" fill="var(--chart-3)" name={t("psi")} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartFrame>
        <ChartFrame
          title={t("maeTitle")}
          description={t("maeDescription", { card: fmt(latest.card_mae) })}
          columns={[t("date"), t("mae"), t("coverage"), t("statusColumn")]}
          rows={history.map((c) => [
            c.computed_at.slice(0, 10),
            fmt(c.real_mae),
            c.real_coverage === null || c.real_coverage === undefined
              ? "—"
              : `${Math.round(c.real_coverage * 100)}%`,
            t(`status.${c.status}`),
          ])}
        >
          {history.every((c) => c.real_mae === null || c.real_mae === undefined) ? (
            <p className="text-sm text-muted-foreground">{t("maeEmpty")}</p>
          ) : (
            <div className="h-64" aria-hidden>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  accessibilityLayer={false}
                  data={history}
                  margin={{ top: 8, right: 8, bottom: 0, left: -16 }}
                >
                  <CartesianGrid stroke="var(--border)" strokeDasharray="2 4" vertical={false} />
                  <XAxis dataKey="label" tick={AXIS} tickLine={false} />
                  <YAxis tick={AXIS} tickLine={false} axisLine={false} unit=" h" />
                  <Tooltip contentStyle={TIP} />
                  {latest.card_mae ? (
                    <ReferenceLine
                      y={latest.card_mae}
                      stroke="var(--muted-foreground)"
                      strokeDasharray="4 4"
                    />
                  ) : null}
                  <Line
                    dataKey="real_mae"
                    stroke="var(--chart-1)"
                    strokeWidth={2}
                    dot
                    connectNulls
                    name={t("mae")}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartFrame>
      </div>
      <p className="text-13 text-muted-foreground">{t("footnote")}</p>
    </section>
  );
}
