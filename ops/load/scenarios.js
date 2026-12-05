// Scenario load test (SG-31): POST /v1/scenarios for a saved plan. Threshold p95 < 2 s,
// errors < 1%. Needs K6_TOKENS (supervisor), DEPARTMENT_ID and TARGET_DATE with a saved plan.
import { sleep } from "k6";
import http from "k6/http";
import { API, DEPT, headers, ok, pace, STAGES, TARGET_DATE, TOKENS, warmUp } from "./common.js";

export const options = {
  scenarios: {
    scenarios: { executor: "ramping-vus", startVUs: 0, stages: STAGES, gracefulRampDown: "10s" },
  },
  thresholds: {
    "http_req_duration{kind:scenarios}": ["p(95)<2000"],
    http_req_failed: ["rate<0.01"],
  },
  summaryTrendStats: ["avg", "min", "med", "p(90)", "p(95)", "max"],
};

export function setup() {
  if (!TOKENS.length || !DEPT || !TARGET_DATE) {
    throw new Error("scenarios.js needs K6_TOKENS, DEPARTMENT_ID and TARGET_DATE");
  }
  return { warm: warmUp() };
}

export default function () {
  const opts = headers(__VU);
  opts.tags = { kind: "scenarios" };
  const body = JSON.stringify({ department_id: DEPT, target_date: TARGET_DATE });
  ok(http.post(`${API}/v1/scenarios`, body, opts), "scenario");
  sleep(pace(25));
}
