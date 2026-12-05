import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/hooks/use-me", () => ({ accessToken: async () => "token" }));

import { exportAudit } from "./use-admin";
import { downloadRejected } from "./use-imports";
import { exportShiftsCsv } from "./use-shifts";

const csv = () =>
  new Response("date,reason\n2026-09-09,patients out of range\n", {
    status: 200,
    headers: { "Content-Type": "text/csv" },
  });

// The client reads the body once for parseAs "blob"; reading the Response again threw
// "body already used", so no CSV ever downloaded (SG-26 journey 4).
describe("CSV downloads", () => {
  afterEach(() => vi.unstubAllGlobals());

  it.each([
    ["rejected rows", () => downloadRejected("dept", "job")],
    ["shift export", () => exportShiftsCsv("dept", "2026-09-01", "2026-09-30", "fresh")],
    ["audit export", () => exportAudit("dept", {}, "fresh")],
  ])("%s resolves to the file", async (_name, download) => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => csv()),
    );
    const blob = await download();
    expect(await blob.text()).toContain("patients out of range");
  });
});
