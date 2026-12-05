import "fake-indexeddb/auto";
import { createStore } from "idb-keyval";
import { describe, expect, it } from "vitest";
import { enqueue, flush, type OutboxItem, pending, RejectedError } from "./offline-outbox";

const fields = { ot_labor_hours: 4 };
let n = 0;
const fresh = () => createStore(`outbox-test-${++n}`, "shift-outbox");

describe("offline outbox", () => {
  it("keeps only the latest version per department, each with a new key", async () => {
    const s = fresh();
    const a = await enqueue(
      { departmentId: "d1", shiftId: null, shiftDate: "2026-11-20", fields },
      s,
    );
    const b = await enqueue(
      { departmentId: "d1", shiftId: null, shiftDate: "2026-11-20", fields: { ot_labor_hours: 5 } },
      s,
    );
    const items = await pending(s);
    expect(items).toHaveLength(1);
    expect(items[0]?.fields).toEqual({ ot_labor_hours: 5 });
    expect(a?.key).not.toBe(b?.key);
    expect(b?.key).toMatch(/^shift-[0-9a-f-]{36}$/);
  });

  it("keeps a draft that failed on the network, with the same key, and drops a rejected one", async () => {
    const s = fresh();
    await enqueue({ departmentId: "d1", shiftId: null, shiftDate: "2026-11-20", fields }, s);
    await enqueue({ departmentId: "d2", shiftId: "s-9", shiftDate: "2026-11-20", fields }, s);
    const keys = new Map((await pending(s)).map((i) => [i.departmentId, i.key]));

    const out = await flush(async (item: OutboxItem) => {
      if (item.departmentId === "d1") throw new TypeError("Failed to fetch");
      throw new RejectedError("409");
    }, s);
    expect(out.kept.map((i) => i.departmentId)).toEqual(["d1"]);
    expect(out.rejected.map((i) => i.departmentId)).toEqual(["d2"]);
    const left = await pending(s);
    expect(left).toHaveLength(1);
    expect(left[0]?.key).toBe(keys.get("d1"));
  });

  it("sends and clears queued drafts", async () => {
    const s = fresh();
    await enqueue({ departmentId: "d1", shiftId: null, shiftDate: "2026-11-20", fields }, s);
    const seen: string[] = [];
    const out = await flush(async (item) => {
      seen.push(item.key);
      return { id: "s-1" };
    }, s);
    expect(out.sent).toHaveLength(1);
    expect(out.sent[0]?.id).toBe("s-1");
    expect(seen[0]).toMatch(/^shift-/);
    expect(await pending(s)).toEqual([]);
  });
});
