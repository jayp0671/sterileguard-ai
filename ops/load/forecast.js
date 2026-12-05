// Forecast load test (SG-31): GET next-day and POST compute. Threshold p95 < 1 s, errors < 1%.
// Without K6_TOKENS it measures the public /health and /ready routes only (cold start and
// latency of the free instance); the report says which mode ran.
import { sleep } from "k6";
import http from "k6/http";
import { API, DEPT, headers, ok, pace, STAGES, TARGET_DATE, TOKENS, warmUp } from "./common.js";

const AUTHED = TOKENS.length > 0 && DEPT !== "";

export const options = {
  scenarios: {
    forecast: { executor: "ramping-vus", startVUs: 0, stages: STAGES, gracefulRampDown: "10s" },
  },
  thresholds: {
    "http_req_duration{kind:forecast}": ["p(95)<1000"],
    http_req_failed: ["rate<0.01"],
  },
  summaryTrendStats: ["avg", "min", "med", "p(90)", "p(95)", "max"],
};

export function setup() {
  return { warm: warmUp(), mode: AUTHED ? "authenticated" : "public" };
}

export default function () {
  const opts = headers(__VU);
  if (!AUTHED) {
    ok(http.get(`${API}/health`, { tags: { kind: "forecast" } }), "health");
    ok(http.get(`${API}/ready`, { tags: { kind: "forecast" } }), "ready");
    sleep(1);
    return;
  }
  opts.tags = { kind: "forecast" };
  const next = http.get(`${API}/v1/forecasts/next-day?department_id=${DEPT}`, opts);
  ok(next, "next-day");
  // One compute per four reads keeps each user under 30 POSTs a minute.
  if (TARGET_DATE && __ITER % 4 === 0) {
    const body = JSON.stringify({ department_id: DEPT, target_date: TARGET_DATE });
    ok(http.post(`${API}/v1/forecasts`, body, opts), "compute");
  }
  sleep(pace(100));
}
