import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { RejectedError } from "@/lib/offline-outbox";
import { API, server } from "@/test/msw";
import { sendOutboxItem } from "./offline-sync";

const DEPT = "00000000-0000-4000-8000-000000000003";
const item = {
  key: "shift-11111111-1111-4111-8111-111111111111",
  departmentId: DEPT,
  shiftId: null,
  shiftDate: "2026-11-20",
  fields: { ot_labor_hours: 4 },
  queuedAt: "2026-11-20T20:00:00Z",
};

beforeEach(() => server.resetHandlers());

describe("sendOutboxItem", () => {
  it("creates the shift with the queued Idempotency-Key", async () => {
    let key: string | null = null;
    let body: Record<string, unknown> = {};
    server.use(
      http.post(`${API}/v1/shifts`, async ({ request }) => {
        key = request.headers.get("Idempotency-Key");
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ id: "s-1", status: "draft" }, { status: 201 });
      }),
    );
    await expect(sendOutboxItem(item)).resolves.toEqual({ id: "s-1" });
    expect(key).toBe(item.key);
    expect(body).toMatchObject({
      department_id: DEPT,
      shift_date: "2026-11-20",
      ot_labor_hours: 4,
    });
  });

  it("updates an existing shift with PATCH", async () => {
    let key: string | null = null;
    server.use(
      http.patch(`${API}/v1/shifts/:id`, ({ request, params }) => {
        key = request.headers.get("Idempotency-Key");
        return HttpResponse.json({ id: params.id, status: "draft" });
      }),
    );
    await expect(sendOutboxItem({ ...item, shiftId: "s-7" })).resolves.toEqual({ id: "s-7" });
    expect(key).toBe(item.key);
  });

  it("treats a problem response as final", async () => {
    server.use(
      http.post(`${API}/v1/shifts`, () =>
        HttpResponse.json(
          { type: "about:blank", title: "Conflict", status: 409, detail: "already logged" },
          { status: 409, headers: { "content-type": "application/problem+json" } },
        ),
      ),
    );
    await expect(sendOutboxItem(item)).rejects.toBeInstanceOf(RejectedError);
  });

  it("leaves a network failure retryable", async () => {
    server.use(http.post(`${API}/v1/shifts`, () => HttpResponse.error()));
    const err = await sendOutboxItem(item).catch((e: unknown) => e);
    expect(err).not.toBeInstanceOf(RejectedError);
  });
});
