"use client";

import { useTranslations } from "next-intl";
import {
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import { ChartFrame } from "@/components/chart-frame";
import type { OptionOut, ScenarioOut } from "@/hooks/use-scenarios";
import { changeSummary, chartPoints } from "@/lib/scenarios";
import { useFormats } from "@/lib/use-formats";

type Point = ReturnType<typeof chartPoints>[number];

const SERIES = [
  { kind: "other", fill: "var(--chart-2)", size: 40 },
  { kind: "pareto", fill: "var(--chart-1)", size: 60 },
  { kind: "low", fill: "var(--chart-4)", size: 40 },
  { kind: "minimum", fill: "var(--chart-5)", size: 140 },
] as const;

function Legend() {
  const t = useTranslations("scenarios.chart");
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-13 text-muted-foreground">
      {SERIES.map((s) => (
        <li key={s.kind} className="inline-flex items-center gap-1.5">
          <span
            aria-hidden
            className="inline-block size-2.5 rounded-full"
            style={{ background: s.fill, opacity: s.kind === "low" ? 0.7 : 1 }}
          />
          {t(`series.${s.kind}`)}
        </li>
      ))}
      <li className="inline-flex items-center gap-1.5">
        <span
          aria-hidden
          className="inline-block size-2.5 rounded-full border-2 border-foreground"
        />
        {t("shownAbove")}
      </li>
    </ul>
  );
}

/** Added staff-hours against predicted overtime for every option with the chosen number of
 * volunteers: the recommended minimum highlighted, low-confidence options greyed. */
export function TradeoffChart({
  scenario,
  volunteers,
  selected,
  onSelect,
}: {
  scenario: ScenarioOut;
  volunteers: number;
  selected: OptionOut | undefined;
  onSelect: (option: OptionOut) => void;
}) {
  const t = useTranslations("scenarios.chart");
  const ts = useTranslations("scenarios");
  const { hours } = useFormats();
  const points = chartPoints(scenario, volunteers);
  const target = scenario.target.type === "p50_hours" ? scenario.target.value : undefined;
  const sorted = [...points].sort((a, b) => a.x - b.x || a.y - b.y);
  return (
    <ChartFrame
      title={t("title")}
      description={t("description", { volunteers })}
      columns={[
        t("colChange"),
        t("colAdded"),
        t("colLikely"),
        t("colRange"),
        t("colMeets"),
        t("colNote"),
      ]}
      rows={sorted.map((p) => [
        changeSummary(p.option, ts),
        p.x,
        p.y,
        t("range", { low: hours(p.option.ot_p10), high: hours(p.option.ot_p90) }),
        p.option.meets_target ? t("yes") : t("no"),
        p.kind === "other" ? "" : t(`series.${p.kind}`),
      ])}
    >
      <Legend />
      {/* Numeric axes stay left to right in every locale (SG-32 Part A). */}
      <div className="h-72 w-full" aria-hidden dir="ltr">
        <ResponsiveContainer width="100%" height="100%">
          <ScatterChart
            accessibilityLayer={false}
            margin={{ top: 8, right: 12, bottom: 8, left: -8 }}
          >
            <CartesianGrid stroke="var(--border)" strokeDasharray="2 4" />
            <XAxis
              type="number"
              dataKey="x"
              name={t("colAdded")}
              unit=" h"
              tick={{ fontSize: 12, fill: "var(--muted-foreground)" }}
              tickLine={false}
              axisLine={{ stroke: "var(--border)" }}
            />
            <YAxis
              type="number"
              dataKey="y"
              name={t("likelyOvertime")}
              unit=" h"
              tick={{ fontSize: 12, fill: "var(--muted-foreground)" }}
              tickLine={false}
              axisLine={false}
            />
            <ZAxis type="number" dataKey="z" range={[40, 140]} />
            {target !== undefined ? (
              <ReferenceLine
                y={target}
                stroke="var(--chart-5)"
                strokeDasharray="4 4"
                label={{
                  value: t("target", { hours: hours(target) }),
                  position: "insideTopRight",
                  fontSize: 12,
                  fill: "var(--muted-foreground)",
                }}
              />
            ) : null}
            <Tooltip
              cursor={{ strokeDasharray: "2 4" }}
              contentStyle={{
                background: "var(--popover)",
                border: "1px solid var(--border)",
                borderRadius: 8,
                fontSize: 13,
              }}
              formatter={(value, name) => [t("hoursValue", { hours: hours(Number(value)) }), name]}
              labelFormatter={() => ""}
            />
            {SERIES.map((s) => (
              <Scatter
                key={s.kind}
                name={t(`series.${s.kind}`)}
                data={points.filter((p) => p.kind === s.kind).map((p) => ({ ...p, z: s.size }))}
                fill={s.fill}
                fillOpacity={s.kind === "low" ? 0.6 : 1}
                isAnimationActive={false}
                onClick={(d: { payload?: Point }) => d.payload && onSelect(d.payload.option)}
                cursor="pointer"
              />
            ))}
            {selected ? (
              <Scatter
                name={t("shownAbove")}
                data={[{ x: selected.added_staff_hours, y: selected.ot_p50, z: 140 }]}
                fill="transparent"
                stroke="var(--foreground)"
                strokeWidth={2}
                isAnimationActive={false}
              />
            ) : null}
          </ScatterChart>
        </ResponsiveContainer>
      </div>
    </ChartFrame>
  );
}
