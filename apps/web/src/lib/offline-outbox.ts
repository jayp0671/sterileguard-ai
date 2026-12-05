/**
 * Offline outbox for shift drafts (SG-32 Part B, plan §6.5).
 *
 * When a draft cannot reach the server, its latest version is kept in IndexedDB (idb-keyval)
 * with an Idempotency-Key. It is sent again when the browser is back online. A retry after a
 * lost response reuses the same key, so the API returns the stored result instead of creating
 * a second shift. Only the latest version per department is kept: a newer edit replaces the
 * older one (and gets a new key, because its body differs).
 */
import { createStore, del, entries, set, type UseStore } from "idb-keyval";

export type OutboxItem = {
  /** Idempotency-Key sent with every attempt of this exact body. */
  key: string;
  departmentId: string;
  /** The server id once the shift exists (PATCH), else null (POST). */
  shiftId: string | null;
  shiftDate: string;
  fields: Record<string, unknown>;
  queuedAt: string;
};

export type SendResult = { id: string };
export type Sender = (item: OutboxItem) => Promise<SendResult>;

/** Thrown by a sender when the server answered with a problem: the item will not be retried. */
export class RejectedError extends Error {}

export const OUTBOX_EVENT = "sg:outbox";

let store: UseStore | null = null;
function outboxStore(): UseStore | null {
  if (typeof indexedDB === "undefined") return null;
  store ??= createStore("sterileguard", "shift-outbox");
  return store;
}

function announce() {
  if (typeof window !== "undefined") window.dispatchEvent(new Event(OUTBOX_EVENT));
}

function newKey(): string {
  return `shift-${crypto.randomUUID()}`;
}

/** Keep the latest unsent version of a department's draft. Never throws. */
export async function enqueue(
  item: Omit<OutboxItem, "key" | "queuedAt">,
  s: UseStore | null = outboxStore(),
): Promise<OutboxItem | null> {
  if (!s) return null;
  const full: OutboxItem = { ...item, key: newKey(), queuedAt: new Date().toISOString() };
  try {
    await set(item.departmentId, full, s);
    announce();
    return full;
  } catch {
    return null;
  }
}

export async function pending(s: UseStore | null = outboxStore()): Promise<OutboxItem[]> {
  if (!s) return [];
  try {
    return (await entries<string, OutboxItem>(s)).map(([, v]) => v);
  } catch {
    return [];
  }
}

export async function remove(departmentId: string, s: UseStore | null = outboxStore()) {
  if (!s) return;
  try {
    await del(departmentId, s);
  } finally {
    announce();
  }
}

export type FlushOutcome = {
  sent: { item: OutboxItem; id: string }[];
  rejected: OutboxItem[];
  kept: OutboxItem[];
};

/**
 * Send every queued draft. Sent and rejected items leave the outbox; items that failed on the
 * network stay, with the same key, for the next attempt.
 */
export async function flush(
  send: Sender,
  s: UseStore | null = outboxStore(),
): Promise<FlushOutcome> {
  const out: FlushOutcome = { sent: [], rejected: [], kept: [] };
  for (const item of await pending(s)) {
    try {
      const res = await send(item);
      out.sent.push({ item, id: res.id });
      await remove(item.departmentId, s);
    } catch (err) {
      if (err instanceof RejectedError) {
        out.rejected.push(item);
        await remove(item.departmentId, s);
      } else {
        out.kept.push(item);
      }
    }
  }
  return out;
}
