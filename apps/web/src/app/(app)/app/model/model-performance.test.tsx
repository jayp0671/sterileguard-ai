import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ModelCardView, Performance } from "@/hooks/use-performance";
import { Providers } from "@/test/render";
import { PerformanceBody } from "./model-performance";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

const model: ModelCardView = {
  version: "20261026-0105-de605a9",
  feature_set: "full",
  status: "active",
  gates_passed: true,
  created_at: "2026-10-26T00:00:00Z",
  activated_at: "2026-10-26T01:05:00Z",
  activated_by_role: "cli",
  datasets: ["a76064e0-2f6f-5317-a0f1-e5a322718464"],
  thresholds: [5.67, 12.13],
  thresholds_source: "simulated_provisional",
  holdout: { mae: 0.82, rmse: 1.96, coverage_80: 0.812, mean_width_80: 2.67 },
  feature_sets: {
    full: { mae: 0.82, rmse: 1.96, coverage_80: 0.812, mean_width_80: 2.67 },
    core: { mae: 6.8, rmse: 8.06, coverage_80: 0.903, mean_width_80: 21.66 },
  },
  baselines: { baseline_ridge: 1.91 },
  shap_global: [{ feature: "ot_available_staff", mean_abs_shap: 6.2 }],
  card: {
    intended_use: "Decision support only. Model estimate, not a guarantee.",
    limitations: ["Trained on simulated days."],
    features: ["regular_patients"],
    run_id: "20261026-002617-full-s42",
    trained_at: null,
    gates: [{ name: "interval_coverage", passed: true, required: true, message: "ok" }],
  },
};

const empty: Performance = {
  department_id: "d",
  active: [model],
  registry: null,
  monitoring: { active_alert: false, psi_threshold: 0.2, latest: null, history: [] },
  live: {
    window_days: 30,
    days: 0,
    coverage_target: 0.8,
    daily: [],
    residual_histogram: [],
    confusion: null,
  },
};

const withReal: Performance = {
  ...empty,
  live: {
    window_days: 30,
    days: 2,
    mae: 1.25,
    rmse: 1.46,
    coverage_80: 0.5,
    coverage_target: 0.8,
    bias: 1.25,
    daily: [
      {
        date: "2026-11-02",
        p10: 5,
        p50: 6,
        p90: 7,
        actual: 6.5,
        error: 0.5,
        covered: true,
        predicted_class: "moderate",
      },
      {
        date: "2026-11-03",
        p10: 7,
        p50: 8,
        p90: 9,
        actual: 10,
        error: 2,
        covered: false,
        predicted_class: "moderate",
      },
    ],
    residual_histogram: [{ start: 0.5, end: 2, count: 2 }],
    confusion: null,
  },
};

function show(data: Performance) {
  return render(
    <Providers>
      <PerformanceBody data={data} window={30} onWindow={() => {}} />
    </Providers>,
  );
}

describe("PerformanceBody", () => {
  it("shows the empty state with a link to Log a shift before real actuals exist", () => {
    show(empty);
    expect(
      screen.getByText("Accuracy on logged days appears after approved shift logs exist."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Log a shift" })).toHaveAttribute("href", "/app/log");
    expect(screen.getByText("Provisional (simulated)")).toBeInTheDocument();
    expect(screen.getByText("Simulated holdout: 0.82 h")).toBeInTheDocument();
  });

  it("shows live metrics and every chart has a table alternative", () => {
    show(withReal);
    expect(screen.getByText("1.25 h", { selector: "dd" })).toBeInTheDocument();
    expect(
      screen.getAllByText(/covered 1 of 2 logged days \(50%\); target 80%/).length,
    ).toBeGreaterThan(0);
    const toggles = screen.getAllByRole("button", { name: /view as table/i });
    expect(toggles.length).toBe(3); // predicted vs actual, errors, SHAP
    fireEvent.click(toggles[0] as HTMLElement);
    const table = screen.getAllByRole("table")[0] as HTMLElement;
    expect(within(table).getByText("2026-11-03")).toBeInTheDocument();
  });

  it("renders the model card and the full vs core comparison", () => {
    show(empty);
    expect(
      screen.getByText("Decision support only. Model estimate, not a guarantee."),
    ).toBeInTheDocument();
    expect(screen.getByText("6.80")).toBeInTheDocument();
  });

  it("shows the registry with activate and rollback only for platform admins", () => {
    show({ ...empty, registry: [model, { ...model, version: "v-old", status: "retired" }] });
    expect(screen.getByRole("button", { name: "Roll back" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Activate" })).toBeInTheDocument();
  });
});

describe("Monitoring panel (SG-33)", () => {
  const drift: Performance = {
    ...empty,
    monitoring: {
      active_alert: true,
      psi_threshold: 0.2,
      latest: {
        model_version: "20261026-0105-de605a9",
        feature_set: "full",
        computed_at: "2026-11-29T14:00:00Z",
        status: "drift",
        psi: { regular_patients: 0.31, mf_cases: 0.02 },
        real_mae: null,
        real_coverage: null,
        reasons: ["PSI of regular_patients is 0.310 (above 0.2)"],
        notes: [],
        plan_days: 28,
        metric_days: 0,
        card_mae: 0.82,
      },
      history: [],
    },
  };

  it("shows the banner, the status and the PSI table alternative", () => {
    show(drift);
    expect(screen.getByText("Input drift detected")).toBeInTheDocument();
    expect(screen.getByText("Drift")).toBeInTheDocument();
    expect(screen.getByText("PSI of regular_patients is 0.310 (above 0.2)")).toBeInTheDocument();
    const psiFrame = screen.getByText("Input drift (PSI)").closest("section") as HTMLElement;
    // The PSI chart is the first of the panel's two charts.
    fireEvent.click(
      within(psiFrame).getAllByRole("button", { name: /view as table/i })[0] as HTMLElement,
    );
    expect(within(psiFrame).getByText("Regular patients")).toBeInTheDocument();
    expect(within(psiFrame).getByText("0.310")).toBeInTheDocument();
  });

  it("says why a monitoring chart is empty instead of drawing a blank frame", () => {
    const latest = drift.monitoring.latest as NonNullable<Performance["monitoring"]["latest"]>;
    show({
      ...drift,
      monitoring: { ...drift.monitoring, latest: { ...latest, status: "ok", psi: {} } },
    });
    expect(screen.getByText(/No drift numbers yet/)).toBeInTheDocument();
    expect(screen.getByText(/No real-day error yet/)).toBeInTheDocument();
  });

  it("has no banner when the latest check is ok and says when no check ran", () => {
    show({
      ...empty,
      monitoring: { active_alert: false, psi_threshold: 0.2, latest: null, history: [] },
    });
    expect(screen.queryByText("Input drift detected")).not.toBeInTheDocument();
    expect(screen.getByText(/No drift check has run yet/)).toBeInTheDocument();
  });
});
