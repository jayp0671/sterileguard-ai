/** Status checks for /status (SG-34). Pure so they can be tested without a network. */

export type ServiceState = "up" | "degraded" | "down";

export type StatusResult = {
  api: ServiceState;
  database: ServiceState;
  model: ServiceState;
  modelVersion: string | null;
  checkedAt: string;
};

type Fetch = (url: string, init?: RequestInit) => Promise<Response>;

async function getJson(fetchFn: Fetch, url: string, timeoutMs: number): Promise<unknown | null> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetchFn(url, { signal: controller.signal, cache: "no-store" });
    if (!res.ok && res.status !== 503) return null;
    return await res.json();
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

/**
 * /health says whether the API process answers; /ready says whether the database and the
 * active model are reachable. A free Render instance can take about a minute to wake, so the
 * health call gets a long timeout.
 */
export async function checkStatus(
  fetchFn: Fetch,
  apiUrl: string,
  now: () => Date = () => new Date(),
  timeoutMs = 75_000,
): Promise<StatusResult> {
  const health = asRecord(await getJson(fetchFn, `${apiUrl}/health`, timeoutMs));
  const checkedAt = now().toISOString();
  if (health.status !== "ok") {
    return { api: "down", database: "down", model: "down", modelVersion: null, checkedAt };
  }
  const ready = asRecord(await getJson(fetchFn, `${apiUrl}/ready`, 15_000));
  const checks = asRecord(ready.checks);
  const ok = (name: string): ServiceState =>
    asRecord(checks[name]).ok === true ? "up" : ready.status ? "degraded" : "down";
  const models = asRecord(ready.models);
  const version = typeof models.full === "string" ? models.full : null;
  const database = ok("database");
  const model = ok("model");
  const api: ServiceState = database === "up" && model === "up" ? "up" : "degraded";
  return { api, database, model, modelVersion: version, checkedAt };
}
