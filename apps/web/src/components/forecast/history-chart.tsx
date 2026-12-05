"use client";

import { useTranslations } from "next-intl";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ChartFrame } from "@/components/chart-frame";
import type { HistoryPoint } from "@/hooks/use-forecast";
import { useFormats } from "@/lib/use-formats";

type Translate = (key: "coverageNone" | "coverage", values: Record<string, number>) => string;

/** "In the last 14 days, actual overtime fell inside the range on 11 of 13 days." */
export function coverageSummary(points: HistoryPoint[], days: number, t: Translate): string {
  const logged = points.filter((p) => p.actual !== null && p.actual !== undefined);
  if (logged.length === 0) return t("coverageNone", { days });
  const inside = logged.filter(
    (p) => (p.actual as number) >= p.ot_p10 && (p.actual as number) <= p.ot_p90,
  ).length;
  return t("coverage", { days, inside, logged: logged.length });
}

/** Predicted band (p10 to p90), the most likely line and actual dots, with a table view. */
export function HistoryChart({ points, days = 14 }: { points: HistoryPoint[]; days?: number }) {
  const t = useTranslations("history");
  const f = useFormats();
  const h = (v: number | null | undefined) => (v === null || v === undefined ? "" : f.hours(v));
  const data = points.map((p) => ({
    label: f.shortDate(p.date),
    band: [p.ot_p10, p.ot_p90] as [number, number],
    p50: p.ot_p50,
    actual: p.actual ?? undefined,
  }));
  const summary = coverageSummary(points, days, t);
  return (
    <ChartFrame
      title={t("title", { days })}
      description={summary}
      columns={[t("date"), t("low"), t("mostLikely"), t("high"), t("actual")]}
      rows={points.map((p) => [p.date, h(p.ot_p10), h(p.ot_p50), h(p.ot_p90), h(p.actual)])}
    >
      {/* Numeric axes stay left to right in every locale (SG-32 Part A). */}
      <div className="h-64 w-full" aria-hidden dir="ltr">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            accessibilityLayer={false}
            data={data}
            margin={{ top: 8, right: 8, bottom: 0, left: -16 }}
          >
            <CartesianGrid stroke="var(--border)" strokeDasharray="2 4" vertical={false} />
            <XAxis
              dataKey="label"
              tick={{ fontSize: 12, fill: "var(--muted-foreground)" }}
              tickLine={false}
              axisLine={{ stroke: "var(--border)" }}
            />
            <YAxis
              tick={{ fontSize: 12, fill: "var(--muted-foreground)" }}
              tickLine={false}
              axisLine={false}
              unit=" h"
            />
            <Tooltip
              contentStyle={{
                background: "var(--popover)",
                border: "1px solid var(--border)",
                borderRadius: 8,
                fontSize: 13,
              }}
              formatter={(value, name) => {
                if (Array.isArray(value)) {
                  return [t("rangeHours", { low: h(value[0]), high: h(value[1]) }), t("range")];
                }
                return [
                  t("hoursValue", { value: h(value as number) }),
                  name === "p50" ? t("mostLikely") : t("actual"),
                ];
              }}
            />
            <Area
              dataKey="band"
              stroke="none"
              fill="var(--chart-1)"
              fillOpacity={0.18}
              isAnimationActive={false}
            />
            <Line
              dataKey="p50"
              stroke="var(--chart-1)"
              strokeWidth={2}
              dot={false}
              isAnimationActive={false}
            />
            <Scatter dataKey="actual" fill="var(--chart-5)" isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </ChartFrame>
  );
}
