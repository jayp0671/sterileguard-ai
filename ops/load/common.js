// Shared k6 settings for SterileGuard load tests (SG-31 Part B, plan §15.3).
// Env: API_URL (default staging), K6_TOKENS (comma-separated access tokens of aal2 test users,
// minted by `sg test load`; never committed), DEPARTMENT_ID, TARGET_DATE (YYYY-MM-DD).
// Agent endpoints are never called, so the free NIM quota is not spent.
import { check } from "k6";
import http from "k6/http";

export const API = (__ENV.API_URL || "https://sterileguard-api.onrender.com").replace(/\/$/, "");
export const TOKENS = (__ENV.K6_TOKENS || "").split(",").filter(Boolean);
export const DEPT = __ENV.DEPARTMENT_ID || "";
export const TARGET_DATE = __ENV.TARGET_DATE || "";

// Ramp to 20 virtual users over 30 seconds and hold for 2 minutes.
export const STAGES = [
  { duration: "30s", target: 20 },
  { duration: "2m", target: 20 },
  { duration: "10s", target: 0 },
];

export function headers(vu) {
  const h = { "Content-Type": "application/json", Accept: "application/json" };
  if (TOKENS.length) h.Authorization = `Bearer ${TOKENS[vu % TOKENS.length]}`;
  return { headers: h, tags: {} };
}

// The API limits each user (120/min reads, 30/min forecast POST and scenarios; ADR-0007 notes):
// with few test users the pacing keeps every user under its limit, so a 429 is a real error.
export function pace(perUserPerMinute, vus = 20) {
  const users = Math.max(TOKENS.length, 1);
  const perVu = (perUserPerMinute * users) / vus;
  return 60 / Math.max(perVu, 0.1);
}

/** Warm the free Render instance (it sleeps after 15 idle minutes) before measuring. */
export function warmUp() {
  for (let i = 0; i < 12; i++) {
    const r = http.get(`${API}/ready`, { timeout: "90s" });
    if (r.status === 200) return true;
  }
  return false;
}

export function ok(res, name) {
  return check(res, { [`${name} 2xx`]: (r) => r.status >= 200 && r.status < 300 });
}
