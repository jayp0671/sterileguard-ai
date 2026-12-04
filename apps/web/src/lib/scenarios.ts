import type { OptionOut, ScenarioOut } from "@/hooks/use-scenarios";

/**
 * Levers in display order. Labels live in messages: scenarios.lever.<key> (full label) and
 * scenarios.leverShort.<key> (used in change summaries).
 */
export const LEVERS = [
  { key: "morning_staff_present" },
  { key: "aft_11_staff" },
  { key: "aft_13_staff" },
  { key: "outside_support_staff" },
  { key: "ot_available_staff" },
] as const;

/** A translator for the `scenarios` namespace (useTranslations("scenarios") or a test one). */
export type ScenarioT = (key: string, values?: Record<string, string | number>) => string;

export type LeverKey = (typeof LEVERS)[number]["key"];
export type LeverValues = Record<LeverKey, number>;

export const VOLUNTEERS: LeverKey = "ot_available_staff";
export const DEBOUNCE_MS = 400;

export function leverValues(option: OptionOut): LeverValues {
  return Object.fromEntries(LEVERS.map((l) => [l.key, option.values[l.key] ?? 0])) as LeverValues;
}

/** The grid option for a set of lever values (every stepper position is in the grid). */
export function findOption(scenario: ScenarioOut, values: LeverValues): OptionOut | undefined {
  return scenario.options.find((o) => LEVERS.every((l) => o.values[l.key] === values[l.key]));
}

/** Bounds per lever; volunteers can never exceed the morning staff count. */
export function bounds(
  scenario: ScenarioOut,
  key: LeverKey,
  values: LeverValues,
): [number, number] {
  const [lo, hi] = scenario.bounds[key] ?? [0, 0];
  if (key === VOLUNTEERS) return [lo ?? 0, Math.min(hi ?? 0, values.morning_staff_present)];
  return [lo ?? 0, hi ?? 0];
}

/** Clamp volunteers after the morning count changes. */
export function normalize(scenario: ScenarioOut, values: LeverValues): LeverValues {
  const [, hi] = bounds(scenario, VOLUNTEERS, values);
  return { ...values, [VOLUNTEERS]: Math.min(values[VOLUNTEERS], hi) };
}

export type BurdenClass = "low" | "moderate" | "high";

export function likelyClass(probs: Record<string, number>): BurdenClass {
  const order: BurdenClass[] = ["low", "moderate", "high"];
  return order.reduce((best, c) => ((probs[c] ?? 0) > (probs[best] ?? 0) ? c : best), "low");
}

/** One line per lever that differs from the base plan: "11:00 AM start: 2 to 3". */
export function changeLines(option: OptionOut, base: OptionOut, t: ScenarioT): string[] {
  return LEVERS.filter((l) => option.values[l.key] !== base.values[l.key]).map((l) =>
    t("changeLine", {
      label: t(`lever.${l.key}`),
      from: base.values[l.key] ?? 0,
      to: option.values[l.key] ?? 0,
    }),
  );
}

const signed = (n: number) => (n > 0 ? `+${n}` : `${n}`);

/** Short summary of an option's staff changes, e.g. "+1 at 11:00, +1 outside". */
export function changeSummary(option: OptionOut, t: ScenarioT): string {
  const parts = LEVERS.filter((l) => (option.changes[l.key] ?? 0) !== 0).map((l) =>
    l.key === VOLUNTEERS
      ? t("summaryStay", { count: option.values[l.key] ?? 0 })
      : t("summaryAt", {
          change: signed(option.changes[l.key] ?? 0),
          at: t(`leverShort.${l.key}`),
        }),
  );
  return parts.length ? parts.join(t("listSeparator")) : t("planAsIs");
}

/** Points of the trade-off chart: options with the selected number of volunteers. */
export function chartPoints(scenario: ScenarioOut, volunteers: number) {
  const pareto = new Set(scenario.pareto_ids);
  return scenario.options
    .filter((o) => o.values[VOLUNTEERS] === volunteers)
    .map((o) => ({
      id: o.id,
      x: o.added_staff_hours,
      y: o.ot_p50,
      kind:
        o.id === scenario.minimum_change_id
          ? ("minimum" as const)
          : o.low_confidence
            ? ("low" as const)
            : pareto.has(o.id)
              ? ("pareto" as const)
              : ("other" as const),
      option: o,
    }));
}

const STAFF_LEVERS = LEVERS.filter((l) => l.key !== VOLUNTEERS).map((l) => l.key);

/**
 * The recommendation sentence in the user's language. English comes from the API
 * (sg_ml.scenarios._message); other locales rebuild it here from the same numbers.
 */
export function recommendationMessage(
  scenario: ScenarioOut,
  t: ScenarioT,
  hours: (v: number) => string,
  percent: (v: number) => string,
): string {
  const base = scenario.base;
  const best = scenario.options.find((o) => o.id === scenario.minimum_change_id);
  if (!best) {
    const top = STAFF_LEVERS.map((k) => (scenario.bounds[k]?.[1] ?? 0) - (base.values[k] ?? 0));
    const same = top.every((n) => n === top[0]);
    return same ? t("message.noneEvery", { count: top[0] ?? 0 }) : t("message.noneBounds");
  }
  if (best.id === base.id) {
    return t("message.alreadyMeets", { target: targetText(scenario, t, hours, percent) });
  }
  const parts = STAFF_LEVERS.filter((k) => (best.changes[k] ?? 0) > 0).map((k) =>
    t(`message.add.${k}`, { count: best.changes[k] ?? 0 }),
  );
  const what =
    parts.length === 0
      ? t("message.keep")
      : parts.length === 1
        ? t("message.addOne", { what: parts[0] ?? "" })
        : t("message.addMany", {
            list: parts.slice(0, -1).join(t("listSeparator")),
            last: parts[parts.length - 1] ?? "",
          });
  return t("message.drops", { what, from: hours(base.ot_p50), to: hours(best.ot_p50) });
}

/** "at most 12.1 overtime hours" or "high-burden probability at most 30%". */
export function targetText(
  scenario: ScenarioOut,
  t: ScenarioT,
  hours: (v: number) => string,
  percent: (v: number) => string,
): string {
  return scenario.target.type === "p50_hours"
    ? t("targetHours", { hours: hours(scenario.target.value) })
    : t("targetProbability", { percent: percent(scenario.target.value) });
}
