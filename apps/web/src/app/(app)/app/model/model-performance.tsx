"use client";

import { ApiError } from "@sg/contracts";
import { Activity, ClipboardList } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { toast } from "sonner";
import { ReauthDialog } from "@/components/auth/reauth-dialog";
import { ChartFrame } from "@/components/chart-frame";
import { EmptyState, ErrorState, PageHeader } from "@/components/states";
import { StatusPill } from "@/components/status";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  coverageText,
  type LiveMetrics,
  type ModelCardView,
  type Performance,
  usePerformance,
  useRegistryAction,
} from "@/hooks/use-performance";
import { useFieldText } from "@/lib/plan-fields";
import { useFormats } from "@/lib/use-formats";
import { cn } from "@/lib/utils";
import { MonitoringBanner, MonitoringPanel } from "./monitoring-panel";

/** Two-decimal hours and whole percentages, "—" when missing, in the user's locale. */
function useNumbers() {
  const f = useFormats();
  return {
    ...f,
    h: (v: number | null | undefined, digits = 2) =>
      v === null || v === undefined ? "—" : f.hours(v, digits),
    pct: (v: number | null | undefined) => (v === null || v === undefined ? "—" : f.percent(v)),
  };
}
const AXIS = { fontSize: 12, fill: "var(--muted-foreground)" };
const TIP = {
  background: "var(--popover)",
  border: "1px solid var(--border)",
  borderRadius: 8,
  fontSize: 13,
};

/** Model performance (SG-24 Part B, plan §12.7). */
export function ModelPerformance({ departmentId }: { departmentId: string }) {
  const t = useTranslations("model");
  const [window, setWindow] = useState(30);
  const q = usePerformance(departmentId, window);
  if (q.isPending) return <Skeleton className="h-96" aria-busy="true" />;
  if (q.isError) return <ErrorState title={t("loadFailed")} onRetry={() => q.refetch()} />;
  return <PerformanceBody data={q.data} window={window} onWindow={setWindow} />;
}

export function PerformanceBody({
  data,
  window,
  onWindow,
}: {
  data: Performance;
  window: number;
  onWindow: (w: number) => void;
}) {
  const t = useTranslations("model");
  const { h, pct } = useNumbers();
  const model = data.active.find((m) => m.feature_set === "full") ?? data.active[0];
  const live = data.live;
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        eyebrow={t("eyebrow")}
        title={t("title")}
        description={t("description")}
        actions={
          <label className="flex items-center gap-2 text-sm">
            {t("window")}
            <select
              className="min-h-11 rounded-md border bg-background px-2"
              value={window}
              onChange={(e) => onWindow(Number(e.target.value))}
            >
              {[14, 30, 60, 90].map((w) => (
                <option key={w} value={w}>
                  {t("lastDays", { days: w })}
                </option>
              ))}
            </select>
          </label>
        }
      />
      {data.monitoring ? <MonitoringBanner monitoring={data.monitoring} /> : null}
      {model ? <VersionCard model={model} /> : null}
      <section aria-labelledby="tiles" className="flex flex-col gap-3">
        <h2 id="tiles" className="engraved">
          {t("realAccuracy")}
        </h2>
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Tile
            label={t("tile.mae")}
            value={t("hoursValue", { hours: h(live.mae) })}
            sim={t("hoursValue", { hours: h(model?.holdout.mae) })}
          />
          <Tile
            label={t("tile.coverage")}
            value={pct(live.coverage_80)}
            sim={pct(model?.holdout.coverage_80)}
          />
          <Tile
            label={t("tile.bias")}
            value={
              live.bias === null || live.bias === undefined
                ? "—"
                : t("hoursValue", { hours: `${live.bias > 0 ? "+" : ""}${h(live.bias)}` })
            }
            sim={t("tile.biasSim")}
          />
          <Tile
            label={t("tile.days")}
            value={String(live.days)}
            sim={t("tile.daysSim", { days: live.window_days })}
          />
        </dl>
      </section>
      {live.days === 0 ? (
        <EmptyState
          icon={ClipboardList}
          title={t("emptyTitle")}
          description={t("emptyDescription")}
          action={
            <Button asChild className="min-h-11">
              <Link href="/app/log">{t("logShift")}</Link>
            </Button>
          }
        />
      ) : (
        <LiveCharts live={live} />
      )}
      {data.monitoring ? <MonitoringPanel monitoring={data.monitoring} /> : null}
      {model ? <ModelDetails model={model} /> : null}
      {data.registry ? <Registry registry={data.registry} /> : null}
    </div>
  );
}

function Tile({ label, value, sim }: { label: string; value: string; sim: string }) {
  const t = useTranslations("model");
  return (
    <div className="rounded-lg border bg-card p-4">
      <dt className="engraved">{label}</dt>
      <dd className="mt-1 font-mono text-2xl tabular-nums">{value}</dd>
      <dd className="text-13 text-muted-foreground">{t("tile.simulated", { value: sim })}</dd>
    </div>
  );
}

function VersionCard({ model }: { model: ModelCardView }) {
  const t = useTranslations("model");
  const { mediumDate } = useFormats();
  const provisional = model.thresholds_source !== "real";
  return (
    <section
      aria-label={t("version.title")}
      className="grid gap-3 rounded-lg border bg-card p-4 sm:grid-cols-5"
    >
      <Field label={t("version.version")} value={model.version} mono />
      <Field
        label={t("version.activated")}
        value={
          model.activated_at
            ? t("version.activatedBy", {
                date: mediumDate(model.activated_at.slice(0, 10)),
                who:
                  model.activated_by_role === "platform_admin"
                    ? t("version.platformAdmin")
                    : "sg CLI",
              })
            : "—"
        }
      />
      <Field label={t("featureSet")} value={model.feature_set} />
      <Field
        label={t("version.datasets")}
        value={model.datasets.map((d) => d.slice(0, 8)).join(", ") || "—"}
        mono
      />
      <div>
        <p className="engraved">{t("version.thresholds")}</p>
        <StatusPill
          className="mt-1"
          status={provisional ? "warning" : "good"}
          label={provisional ? t("version.provisional") : t("version.real")}
        />
      </div>
    </section>
  );
}

function Field({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div>
      <p className="engraved">{label}</p>
      <p className={cn("mt-1 break-all", mono && "font-mono text-13")}>{value}</p>
    </div>
  );
}

export function LiveCharts({ live }: { live: LiveMetrics }) {
  const t = useTranslations("model");
  const { h, percent, shortDate } = useNumbers();
  const coverage = coverageText(live, t, percent);
  const points = live.daily.map((d) => ({
    ...d,
    label: shortDate(d.date),
    band: [d.p10, d.p90],
  }));
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <ChartFrame
        title={t("live.title")}
        description={coverage}
        columns={[
          t("live.date"),
          t("live.low"),
          t("live.likely"),
          t("live.high"),
          t("live.actual"),
          t("live.inside"),
        ]}
        rows={live.daily.map((d) => [
          d.date,
          h(d.p10),
          h(d.p50),
          h(d.p90),
          h(d.actual),
          d.covered ? t("live.yes") : t("live.no"),
        ])}
      >
        <div className="h-64" aria-hidden>
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
              accessibilityLayer={false}
              data={points}
              margin={{ top: 8, right: 8, bottom: 0, left: -16 }}
            >
              <CartesianGrid stroke="var(--border)" strokeDasharray="2 4" vertical={false} />
              <XAxis dataKey="label" tick={AXIS} tickLine={false} />
              <YAxis tick={AXIS} tickLine={false} axisLine={false} unit=" h" />
              <Tooltip contentStyle={TIP} />
              <Area
                dataKey="band"
                stroke="none"
                fill="var(--chart-1)"
                fillOpacity={0.18}
                name={t("live.range")}
              />
              <Scatter dataKey="actual" fill="var(--foreground)" name={t("live.actual")} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </ChartFrame>
      <ChartFrame
        title={t("errors.title")}
        description={t("errors.description", { mean: h(live.bias) })}
        columns={[t("errors.from"), t("errors.to"), t("errors.days")]}
        rows={live.residual_histogram.map((b) => [h(b.start), h(b.end), b.count])}
      >
        <div className="h-64" aria-hidden>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              accessibilityLayer={false}
              data={live.residual_histogram.map((b) => ({ ...b, label: h(b.start, 1) }))}
              margin={{ top: 8, right: 8, bottom: 0, left: -16 }}
            >
              <CartesianGrid stroke="var(--border)" strokeDasharray="2 4" vertical={false} />
              <XAxis dataKey="label" tick={AXIS} tickLine={false} unit=" h" />
              <YAxis tick={AXIS} tickLine={false} axisLine={false} allowDecimals={false} />
              <Tooltip contentStyle={TIP} />
              <Bar dataKey="count" fill="var(--chart-2)" name={t("errors.days")} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </ChartFrame>
      <section aria-labelledby="coverage" className="rounded-lg border bg-card p-4 lg:col-span-2">
        <h3 id="coverage" className="engraved">
          {t("coverageTitle")}
        </h3>
        <div className="relative mt-3 h-3 rounded-full bg-muted" aria-hidden>
          <div
            className="absolute inset-y-0 start-0 rounded-full bg-primary"
            style={{ width: `${Math.round((live.coverage_80 ?? 0) * 100)}%` }}
          />
          <div className="absolute inset-y-[-4px] w-0.5 bg-foreground" style={{ left: "80%" }} />
        </div>
        <p className="mt-2 text-sm">{coverage}</p>
      </section>
      {live.confusion ? (
        <section
          aria-labelledby="confusion"
          className="rounded-lg border bg-card p-4 lg:col-span-2"
        >
          <h3 id="confusion" className="engraved">
            {t("confusion.title")}
          </h3>
          <Table>
            <TableCaption className="sr-only">{t("confusion.caption")}</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead>{t("live.actual")}</TableHead>
                {live.confusion.labels.map((l) => (
                  <TableHead key={l} className="text-end">
                    {t.has(`class.${l}`) ? t(`class.${l}`) : l}
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {live.confusion.matrix.map((row, i) => (
                <TableRow key={live.confusion?.labels[i]}>
                  <TableCell>
                    {t.has(`class.${live.confusion?.labels[i]}`)
                      ? t(`class.${live.confusion?.labels[i]}`)
                      : live.confusion?.labels[i]}
                  </TableCell>
                  {row.map((n, j) => (
                    <TableCell
                      key={live.confusion?.labels[j]}
                      className="text-end font-mono tabular-nums"
                    >
                      {n}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </section>
      ) : null}
    </div>
  );
}

/** A model feature in words: plan field labels, then engineered features, then the raw name. */
export function useFeatureName() {
  const t = useTranslations("model.featureName");
  const ft = useFieldText();
  const one = (name: string): string =>
    t.has(name) ? t(name) : ft.label(name, name.replaceAll("_", " "));
  return (name: string) =>
    name.endsWith("__missing") ? t("missing", { name: one(name.slice(0, -9)) }) : one(name);
}

function ModelDetails({ model }: { model: ModelCardView }) {
  const t = useTranslations("model");
  const { h, pct } = useNumbers();
  const featureName = useFeatureName();
  const shap = model.shap_global.map((s) => ({
    feature: featureName(s.feature),
    value: s.mean_abs_shap ?? 0,
  }));
  const sets = Object.entries(model.feature_sets);
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <ChartFrame
        title={t("shap.title")}
        description={t("shap.description")}
        columns={[t("shap.input"), t("shap.mean")]}
        rows={shap.map((s) => [s.feature, h(s.value)])}
      >
        <div className="h-72" aria-hidden>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              accessibilityLayer={false}
              data={shap}
              layout="vertical"
              margin={{ top: 0, right: 8, bottom: 0, left: 0 }}
            >
              <XAxis type="number" tick={AXIS} unit=" h" />
              <YAxis type="category" dataKey="feature" tick={AXIS} width={150} interval={0} />
              <Tooltip contentStyle={TIP} />
              <Bar dataKey="value" fill="var(--chart-1)" name={t("shap.meanShort")} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </ChartFrame>
      <section aria-labelledby="sets" className="min-w-0 rounded-lg border bg-card p-4">
        <h3 id="sets" className="engraved">
          {t("sets.title")}
        </h3>
        <Table>
          <TableCaption className="sr-only">{t("sets.caption")}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead>{t("featureSet")}</TableHead>
              <TableHead className="text-end">{t("sets.mae")}</TableHead>
              <TableHead className="text-end">{t("sets.rmse")}</TableHead>
              <TableHead className="text-end">{t("sets.coverage")}</TableHead>
              <TableHead className="text-end">{t("sets.width")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {sets.map(([name, m]) => (
              <TableRow key={name}>
                <TableCell>{t.has(`sets.name.${name}`) ? t(`sets.name.${name}`) : name}</TableCell>
                <TableCell className="text-end font-mono tabular-nums">{h(m.mae)}</TableCell>
                <TableCell className="text-end font-mono tabular-nums">{h(m.rmse)}</TableCell>
                <TableCell className="text-end font-mono tabular-nums">
                  {pct(m.coverage_80)}
                </TableCell>
                <TableCell className="text-end font-mono tabular-nums">
                  {h(m.mean_width_80)}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </section>
      <section
        aria-labelledby="card"
        className="flex flex-col gap-3 rounded-lg border bg-card p-4 lg:col-span-2"
      >
        <h3 id="card" className="text-base font-semibold">
          {t("card.title")}
        </h3>
        <div>
          <p className="engraved">{t("card.intendedUse")}</p>
          <p className="mt-1 max-w-prose text-sm">{model.card.intended_use}</p>
        </div>
        <div>
          <p className="engraved">{t("card.limitations")}</p>
          <ul className="mt-1 list-disc ps-5 text-sm">
            {model.card.limitations.map((l) => (
              <li key={l}>{l}</li>
            ))}
          </ul>
        </div>
        <div>
          <p className="engraved">{t("card.data")}</p>
          <p className="mt-1 text-sm">
            {t("card.dataText", {
              run: model.card.run_id ?? "—",
              features: model.card.features.length,
              datasets: model.datasets.length,
            })}
          </p>
        </div>
        <div>
          <p className="engraved">{t("card.gates")}</p>
          <ul className="mt-1 flex flex-col gap-1 text-sm">
            {model.card.gates.map((g) => (
              <li key={g.name} className="flex flex-wrap items-center gap-2">
                <StatusPill
                  status={g.passed ? "good" : g.required ? "critical" : "info"}
                  label={
                    g.passed
                      ? t("gate.passed")
                      : g.required
                        ? t("gate.failed")
                        : t("gate.notMeasured")
                  }
                />
                <span className="font-mono text-13">{g.name}</span>
                <span className="text-muted-foreground">{g.message}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>
    </div>
  );
}

export function Registry({ registry }: { registry: ModelCardView[] }) {
  const t = useTranslations("model");
  const { h } = useNumbers();
  const action = useRegistryAction();
  const [pending, setPending] = useState<{
    action: "activate" | "rollback";
    model: ModelCardView;
  } | null>(null);
  return (
    <section aria-labelledby="registry" className="flex flex-col gap-3">
      <h2 id="registry" className="engraved">
        {t("registry.title")}
      </h2>
      <Table>
        <TableCaption className="sr-only">{t("registry.caption")}</TableCaption>
        <TableHeader>
          <TableRow>
            <TableHead>{t("version.version")}</TableHead>
            <TableHead>{t("featureSet")}</TableHead>
            <TableHead>{t("registry.status")}</TableHead>
            <TableHead>{t("registry.gates")}</TableHead>
            <TableHead className="text-end">{t("registry.mae")}</TableHead>
            <TableHead>{t("registry.actions")}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {registry.map((m) => (
            <TableRow key={m.version}>
              <TableCell className="font-mono text-13">{m.version}</TableCell>
              <TableCell>{m.feature_set}</TableCell>
              <TableCell>
                {t.has(`registry.state.${m.status}`) ? t(`registry.state.${m.status}`) : m.status}
              </TableCell>
              <TableCell>
                <StatusPill
                  status={m.gates_passed ? "good" : "warning"}
                  label={m.gates_passed ? t("gate.passed") : t("gate.notPassed")}
                />
              </TableCell>
              <TableCell className="text-end font-mono tabular-nums">{h(m.holdout.mae)}</TableCell>
              <TableCell className="flex gap-2">
                {m.status !== "active" ? (
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={!m.gates_passed}
                    onClick={() => setPending({ action: "activate", model: m })}
                  >
                    {t("registry.activate")}
                  </Button>
                ) : (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setPending({ action: "rollback", model: m })}
                  >
                    {t("registry.rollback")}
                  </Button>
                )}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <ReauthDialog
        open={pending !== null}
        onOpenChange={(o) => !o && setPending(null)}
        action={
          pending?.action === "rollback"
            ? t("registry.reauthRollback")
            : t("registry.reauthActivate")
        }
        onVerified={async (freshToken) => {
          if (!pending) return;
          try {
            const out = await action.mutateAsync({
              action: pending.action,
              version: pending.model.version,
              featureSet: pending.model.feature_set,
              freshToken,
            });
            toast.success(t("registry.done", { version: out?.version ?? pending.model.version }));
          } catch (err) {
            toast.error(err instanceof ApiError ? (err.detail ?? err.title) : t("registry.failed"));
          } finally {
            setPending(null);
          }
        }}
      />
      <p className="flex items-center gap-2 text-13 text-muted-foreground">
        <Activity className="size-4" aria-hidden /> {t("registry.audited")}
      </p>
    </section>
  );
}
