import type { components } from "@sg/contracts";

/**
 * Synthetic responses for the visual tests (SG-31 Part C). Typed against the OpenAPI contract,
 * so a schema change that breaks a screen also breaks `tsc` here. No real data, no names: the
 * department is a made-up demo department and the user has no display name.
 */

type S = components["schemas"];

export const DEPT = "00000000-0000-4000-8000-000000000d01";
export const USER_ID = "00000000-0000-4000-8000-000000000a11";
export const TARGET_DATE = "2026-11-03";
/** The evening before the target date, 6 PM in New York: what the screens assume. */
export const NOW = "2026-11-02T23:00:00Z";

export const me: S["Me"] = {
  id: USER_ID,
  aal: "aal2",
  display_name: null,
  locale: "en",
  theme: "system",
  memberships: [
    {
      department_id: DEPT,
      department_name: "Demo Dental Central Sterile",
      roles: ["supervisor", "dept_admin"],
    },
  ],
};

export const policies: S["PoliciesOut"] = {
  all_accepted: true,
  policies: [
    { policy: "terms", version: "1.0.0", accepted: true, accepted_at: "2026-10-01T12:00:00Z" },
    { policy: "privacy", version: "1.0.0", accepted: true, accepted_at: "2026-10-01T12:00:00Z" },
  ],
};

const planValues = {
  regular_patients: 420,
  morning_staff_present: 3,
  mf_cases: 22,
  student_clinic_sessions: 4,
  aft_11_staff: 2,
  aft_13_staff: 1,
  aft_15_staff: 2,
  outside_support_staff: 1,
  ot_available_staff: 2,
  washers_up: 2,
  sterilizers_up: 1,
  carryover_backlog_estimate: 2,
  is_holiday: false,
  academic_event: "none",
} as S["PlanOut"]["values"];

export const plan: S["PlanOut"] = {
  department_id: DEPT,
  date: TARGET_DATE,
  suggested: false,
  status: "final",
  values: planValues,
  sources: {},
  missing: [],
  updated_at: "2026-11-02T20:00:00Z",
};

const driver = (
  rank: number,
  feature: string,
  value: string,
  hours: number,
  sign: "pos" | "neg",
): S["DriverOut"] => ({
  rank,
  feature,
  value,
  contribution_hours: hours,
  text_key: `drivers.${feature}.${sign}`,
  text_params: { value, hours: Math.abs(hours) },
  default_text: feature,
});

export const forecast: S["ForecastOut"] = {
  id: "00000000-0000-4000-8000-0000000000f1",
  department_id: DEPT,
  target_date: TARGET_DATE,
  plan_id: "00000000-0000-4000-8000-0000000000b1",
  model_version: "20261026-0105-de605a9",
  feature_set: "full",
  ot_p10: 6.2,
  ot_p50: 8.4,
  ot_p90: 11.1,
  burden_class: "moderate",
  burden_probs: { low: 0.1, moderate: 0.62, high: 0.28 },
  thresholds: { low_max: 5.7, moderate_max: 12.1, source: "simulated_provisional" },
  trigger: "manual",
  created_at: "2026-11-02T21:00:00Z",
  disclaimer: "Model estimate, not a guarantee.",
  drivers: [
    driver(1, "ot_available_staff", "2", 3.1, "pos"),
    driver(2, "sterilizers_up", "1", 1.2, "pos"),
    driver(3, "aft_11_staff", "2", -0.8, "neg"),
  ],
};

export const history: S["HistoryPoint"][] = Array.from({ length: 14 }, (_, i) => {
  const day = new Date(Date.UTC(2026, 9, 20 + i));
  const p50 = 7 + ((i * 37) % 9) / 2;
  return {
    date: day.toISOString().slice(0, 10),
    model_version: "20261026-0105-de605a9",
    ot_p10: p50 - 2,
    ot_p50: p50,
    ot_p90: p50 + 3,
    actual: i < 12 ? p50 + (((i * 53) % 7) - 3) / 2 : null,
  };
});

const BASE = {
  morning_staff_present: 3,
  aft_11_staff: 2,
  aft_13_staff: 1,
  outside_support_staff: 1,
  ot_available_staff: 2,
};
type Key = keyof typeof BASE;
const HOURS: Record<Key, number> = {
  morning_staff_present: 8,
  aft_11_staff: 4,
  aft_13_staff: 2,
  outside_support_staff: 8,
  ot_available_staff: 0,
};

function option(m: number, a: number, v: number): S["OptionOut"] {
  const values = {
    ...BASE,
    morning_staff_present: 3 + m,
    aft_11_staff: 2 + a,
    ot_available_staff: v,
  };
  const changes = Object.fromEntries(
    Object.entries(values).map(([k, x]) => [k, x - BASE[k as Key]]),
  );
  const p50 = 12 - m * 3 - a * 2.5;
  return {
    id: `m${m}.a${a}.v${v}`,
    values,
    changes,
    ot_p10: p50 - 2,
    ot_p50: p50,
    ot_p90: p50 + 3,
    burden_probs:
      p50 > 10 ? { low: 0.1, moderate: 0.3, high: 0.6 } : { low: 0.3, moderate: 0.6, high: 0.1 },
    added_staff_hours: m * 8 + a * 4,
    meets_target: p50 <= 10,
    low_confidence: m === 1 && a === 1,
    what_if: v !== BASE.ot_available_staff,
  };
}

const options = [0, 1].flatMap((m) => [0, 1].flatMap((a) => [1, 2].map((v) => option(m, a, v))));

export const scenario: S["ScenarioOut"] = {
  id: "00000000-0000-4000-8000-0000000000c1",
  department_id: DEPT,
  target_date: TARGET_DATE,
  forecast_id: forecast.id,
  model_version: forecast.model_version,
  base: option(0, 0, 2),
  options,
  pareto_ids: ["m0.a0.v2", "m0.a1.v2", "m1.a0.v2"],
  minimum_change_id: "m0.a1.v2",
  target: { type: "p50_hours", value: 10 },
  message:
    "Add 1 staff starting at 11:00. Predicted overtime drops from 12 to 9.5 hours (most likely).",
  bounds: {
    morning_staff_present: [3, 4],
    aft_11_staff: [2, 3],
    aft_13_staff: [1, 1],
    outside_support_staff: [1, 1],
    ot_available_staff: [1, 2],
  },
  window_hours: HOURS,
  applied: false,
  applied_option_id: null,
  applied_at: null,
  created_at: "2026-11-02T21:00:00Z",
  disclaimer: "Model estimate, not a guarantee.",
};

export const briefing: S["BriefingOut"] = {
  text:
    "Tomorrow looks moderately busy: about 8 overtime hours are most likely (6 to 11). " +
    "Having one sterilizer down drives most of it.",
  source: "template",
  model: null,
  prompt_version: "visual",
  ai_note: "Written from a template for the visual tests.",
  disclaimer: "Model estimate, not a guarantee.",
};

/** POST routes the screens call on load (read-only in effect). */
// SG-32 Part D: two unread and one read notification, timed before NOW.
export const notifications: S["NotificationList"] = {
  unread: 2,
  items: [
    {
      id: "00000000-0000-4000-8000-0000000000f1",
      type: "high_overtime",
      department_id: DEPT,
      payload: { target_date: TARGET_DATE, ot_p50: 8.4, burden_class: "Moderate" },
      read_at: null,
      created_at: "2026-11-02T22:05:00Z",
    },
    {
      id: "00000000-0000-4000-8000-0000000000f2",
      type: "shift_awaiting_approval",
      department_id: DEPT,
      payload: { shift_date: "2026-11-02" },
      read_at: null,
      created_at: "2026-11-02T20:40:00Z",
    },
    {
      id: "00000000-0000-4000-8000-0000000000f3",
      type: "import_committed",
      department_id: DEPT,
      payload: {},
      read_at: "2026-11-01T15:00:00Z",
      created_at: "2026-11-01T14:10:00Z",
    },
  ],
};

export const notificationPrefs: S["NotificationPrefs"] = {
  email_alerts: true,
  alert_threshold_override: 6.5,
};

export const postRoutes: Record<string, unknown> = {
  "/v1/agents/briefing": briefing,
};

/** GET routes the screens under test call. Anything else answers 404 and is logged. */
export const routes: Record<string, unknown> = {
  "/health": { status: "ok", version: "visual" },
  "/v1/me": me,
  "/v1/me/policies": policies,
  "/v1/forecasts/next-day": forecast,
  "/v1/forecasts/history": history,
  [`/v1/plans/${TARGET_DATE}`]: plan,
  "/v1/scenarios/latest": scenario,
  "/v1/notifications": notifications,
  "/v1/me/notification-prefs": notificationPrefs,
};
