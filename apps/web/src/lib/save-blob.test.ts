import { afterEach, describe, expect, it, vi } from "vitest";
import { saveBlob } from "./save-blob";

describe("saveBlob", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("clicks an attached link and revokes the URL only later", () => {
    vi.useFakeTimers();
    const create = vi.fn(() => "blob:test/1");
    const revoke = vi.fn();
    Object.assign(URL, { createObjectURL: create, revokeObjectURL: revoke });
    let clicked: HTMLAnchorElement | null = null;
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      expect(this.isConnected).toBe(true);
      clicked = this;
    });

    saveBlob(new Blob(["a,b\n"], { type: "text/csv" }), "rejected-week.csv");

    expect(clicked).not.toBeNull();
    expect(clicked!.download).toBe("rejected-week.csv");
    expect(clicked!.getAttribute("href")).toBe("blob:test/1");
    expect(clicked!.isConnected).toBe(false);
    expect(revoke).not.toHaveBeenCalled();
    vi.runAllTimers();
    expect(revoke).toHaveBeenCalledWith("blob:test/1");
  });
});
