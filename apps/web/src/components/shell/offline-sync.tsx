"use client";

import { ApiError } from "@sg/contracts";
import { useQueryClient } from "@tanstack/react-query";
import { CloudOff } from "lucide-react";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { useOnline } from "@/hooks/use-install-prompt";
import { accessToken } from "@/hooks/use-me";
import type { ShiftFields } from "@/hooks/use-shifts";
import { api } from "@/lib/api";
import {
  flush,
  OUTBOX_EVENT,
  type OutboxItem,
  pending,
  RejectedError,
  type SendResult,
} from "@/lib/offline-outbox";
import { loadDraft, saveDraft } from "@/lib/shift-log";

/** The form listens for this to learn the server id of a draft it queued while offline. */
export const OUTBOX_SYNCED_EVENT = "sg:outbox-synced";
export type OutboxSynced = { departmentId: string; shiftDate: string; id: string };

const RETRY_MS = 60_000;

/** Send one queued draft with its Idempotency-Key. A problem response is final. */
export async function sendOutboxItem(item: OutboxItem): Promise<SendResult> {
  const headers = { "Idempotency-Key": item.key };
  const fields = item.fields as ShiftFields;
  try {
    if (item.shiftId) {
      const { data } = await api(accessToken).PATCH("/v1/shifts/{shift_id}", {
        params: { path: { shift_id: item.shiftId } },
        body: { department_id: item.departmentId, ...fields },
        headers,
      });
      if (!data) throw new Error("empty shift response");
      return { id: data.id };
    }
    const { data } = await api(accessToken).POST("/v1/shifts", {
      body: { department_id: item.departmentId, shift_date: item.shiftDate, ...fields, plan: null },
      headers,
    });
    if (!data) throw new Error("empty shift response");
    return { id: data.id };
  } catch (err) {
    if (err instanceof ApiError) throw new RejectedError(err.detail ?? err.title);
    throw err;
  }
}

/** Record the new server id in the device draft, so later edits PATCH the same shift. */
function adoptServerId(item: OutboxItem, id: string) {
  const draft = loadDraft(item.departmentId);
  if (draft && !draft.serverId && draft.shiftDate === item.shiftDate) {
    saveDraft(item.departmentId, { ...draft, serverId: id });
  }
  window.dispatchEvent(
    new CustomEvent<OutboxSynced>(OUTBOX_SYNCED_EVENT, {
      detail: { departmentId: item.departmentId, shiftDate: item.shiftDate, id },
    }),
  );
}

/**
 * Sends queued shift drafts when the browser is back online (on load, on the `online` event
 * and every minute), and shows "Offline, will sync" while anything waits or the device is
 * offline. Mounted once in the app shell.
 */
export function OfflineSync() {
  const t = useTranslations("offline");
  const online = useOnline();
  const qc = useQueryClient();
  const [count, setCount] = useState(0);
  const busy = useRef(false);

  const refresh = useCallback(async () => setCount((await pending()).length), []);

  const sync = useCallback(async () => {
    if (busy.current || !navigator.onLine) return;
    busy.current = true;
    try {
      const out = await flush(sendOutboxItem);
      for (const { item, id } of out.sent) adoptServerId(item, id);
      if (out.sent.length > 0) {
        toast.success(t("synced", { count: out.sent.length }));
        await qc.invalidateQueries({ queryKey: ["shifts"] });
      }
      if (out.rejected.length > 0) toast.error(t("rejected"));
    } finally {
      busy.current = false;
      await refresh();
    }
  }, [qc, refresh, t]);

  useEffect(() => {
    void sync();
    const onChange = () => void refresh();
    const onOnline = () => void sync();
    window.addEventListener(OUTBOX_EVENT, onChange);
    window.addEventListener("online", onOnline);
    const timer = setInterval(() => void sync(), RETRY_MS);
    return () => {
      window.removeEventListener(OUTBOX_EVENT, onChange);
      window.removeEventListener("online", onOnline);
      clearInterval(timer);
    };
  }, [sync, refresh]);

  if (online && count === 0) return null;
  return (
    <span
      role="status"
      className="inline-flex min-h-8 items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/10 px-2.5 text-xs font-medium"
    >
      <CloudOff className="size-3.5" aria-hidden />
      {count > 0 ? t("willSync", { count }) : t("offlineNow")}
    </span>
  );
}
