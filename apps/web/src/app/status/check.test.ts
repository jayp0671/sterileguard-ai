import { describe, expect, it } from "vitest";
import { checkStatus } from "./check";

const API = "https://api.example";
const now = () => new Date("2026-12-05T12:00:00Z");

function fakeFetch(answers: Record<string, { status: number; body?: unknown } | "throw">) {
  return async (url: string) => {
    const a = answers[url];
    if (!a || a === "throw") throw new TypeError("network");
    return new Response(JSON.stringify(a.body ?? {}), { status: a.status });
  };
}

describe("checkStatus", () => {
  it("is up when health and every ready check pass", async () => {
    const r = await checkStatus(
      fakeFetch({
        [`${API}/health`]: { status: 200, body: { status: "ok" } },
        [`${API}/ready`]: {
          status: 200,
          body: {
            status: "ready",
            checks: { database: { ok: true }, model: { ok: true } },
            models: { full: "20261026-0105-de605a9" },
          },
        },
      }),
      API,
      now,
    );
    expect(r).toEqual({
      api: "up",
      database: "up",
      model: "up",
      modelVersion: "20261026-0105-de605a9",
      checkedAt: "2026-12-05T12:00:00.000Z",
    });
  });

  it("is degraded when ready answers 503 with a failing check", async () => {
    const r = await checkStatus(
      fakeFetch({
        [`${API}/health`]: { status: 200, body: { status: "ok" } },
        [`${API}/ready`]: {
          status: 503,
          body: { status: "not ready", checks: { database: { ok: true }, model: { ok: false } } },
        },
      }),
      API,
      now,
    );
    expect(r.api).toBe("degraded");
    expect(r.database).toBe("up");
    expect(r.model).toBe("degraded");
    expect(r.modelVersion).toBeNull();
  });

  it("is down when the API does not answer", async () => {
    const r = await checkStatus(fakeFetch({ [`${API}/health`]: "throw" }), API, now);
    expect(r).toMatchObject({ api: "down", database: "down", model: "down" });
  });
});
