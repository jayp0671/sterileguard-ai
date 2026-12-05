// Forecast load test (SG-31): GET next-day and POST compute. Threshold p95 < 1 s, errors < 1%.
// Without K6_TOKENS it measures the public /health and /ready routes only (cold start and
// latency of the free instance); the report says which mode ran.
//
// Public mode sends a steady 100 requests a minute. Every virtual user shares the runner's IP,
// and the API allows one IP 120 requests a minute, so the 20-user ramp would mostly measure the
// limiter (the first run, 2026-12-05, saw 76% 429s while p95 stayed at 495 ms).
import { sleep } from "k6";
import http from "k6/http";
import { API, DEPT, headers, ok, pace, STAGES, TARGET_DATE, TOKENS, warmUp } from "./common.js";

const AUTHED = TOKENS.length > 0 && DEPT !== "";

/** Under the API's per-IP limit (120/min), with room for the warm-up requests. */
export const PUBLIC_RATE_PER_MINUTE = 100;

export const options = {
  scenarios: {
    forecast: AUTHED
      ? { executor: "ramping-vus", startVUs: 0, stages: STAGES, gracefulRampDown: "10s" }
      : {
          executor: "constant-arrival-rate",
          rate: PUBLIC_RATE_PER_MINUTE,
          timeUnit: "1m",
          duration: "2m30s",
          preAllocatedVUs: 5,
          maxVUs: 20,
        },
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
    // One request per iteration; the arrival rate sets the pace.
    const path = __ITER % 2 === 0 ? "health" : "ready";
    ok(http.get(`${API}/${path}`, { tags: { kind: "forecast" } }), path);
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
