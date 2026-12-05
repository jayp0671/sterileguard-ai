"use client";

import Link from "next/link";
import { useFormatter, useTranslations } from "next-intl";
import { useEffect, useId, useState } from "react";
import { toast } from "sonner";
import { notificationHref, useNotificationText } from "@/components/shell/notification-bell";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useMarkRead,
  useNotificationPrefs,
  useNotifications,
  useSaveNotificationPrefs,
} from "@/hooks/use-notifications";
import { cn } from "@/lib/utils";

/** Notifications (SG-32 Part D): the latest 50 and the person's alert preferences. */
export default function NotificationsPage() {
  const t = useTranslations("notifications");
  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-10 px-4 py-10">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <p className="text-sm text-muted-foreground">{t("description")}</p>
      </header>
      <NotificationList />
      <Preferences />
    </main>
  );
}

function NotificationList() {
  const t = useTranslations("notifications");
  const format = useFormatter();
  const q = useNotifications(50);
  const mark = useMarkRead();
  const text = useNotificationText();
  if (q.isPending) return <Skeleton className="h-48" aria-busy="true" />;
  if (q.isError) return <p className="text-sm text-destructive">{t("loadFailed")}</p>;
  const { items, unread } = q.data;
  return (
    <section aria-labelledby="notif-list" className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-3">
        <h2 id="notif-list" className="font-medium">
          {t("unreadCount", { count: unread })}
        </h2>
        {unread > 0 ? (
          <Button variant="secondary" size="sm" onClick={() => mark.mutate({ all: true })}>
            {t("markAllRead")}
          </Button>
        ) : null}
      </div>
      {items.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("empty")}</p>
      ) : (
        <ul className="divide-y rounded-lg border">
          {items.map((n) => (
            <li key={n.id} className="flex items-start justify-between gap-3 px-4 py-3">
              <div className="flex flex-col gap-0.5">
                <Link
                  href={notificationHref(n)}
                  className={cn(
                    "text-sm underline-offset-4 hover:underline",
                    !n.read_at && "font-medium",
                  )}
                >
                  {!n.read_at ? <span className="sr-only">{t("unread")} </span> : null}
                  {text(n)}
                </Link>
                <span className="text-xs text-muted-foreground">
                  {format.dateTime(new Date(n.created_at), {
                    dateStyle: "medium",
                    timeStyle: "short",
                  })}
                </span>
              </div>
              {!n.read_at ? (
                <Button variant="ghost" size="sm" onClick={() => mark.mutate({ ids: [n.id] })}>
                  {t("markRead")}
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Preferences() {
  const t = useTranslations("notifications.prefs");
  const q = useNotificationPrefs();
  const save = useSaveNotificationPrefs();
  const emailId = useId();
  const thresholdId = useId();
  const [email, setEmail] = useState(true);
  const [threshold, setThreshold] = useState("");
  useEffect(() => {
    if (!q.data) return;
    setEmail(q.data.email_alerts ?? true);
    const o = q.data.alert_threshold_override;
    setThreshold(o === null || o === undefined ? "" : String(o));
  }, [q.data]);
  const value = threshold.trim() === "" ? null : Number(threshold);
  const invalid = value !== null && (!Number.isFinite(value) || value < 0 || value > 100);
  return (
    <section aria-labelledby="notif-prefs" className="flex flex-col gap-4">
      <h2 id="notif-prefs" className="font-medium">
        {t("title")}
      </h2>
      <p className="text-sm text-muted-foreground">{t("inAppNote")}</p>
      {q.isPending ? (
        <Skeleton className="h-24" aria-busy="true" />
      ) : (
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (invalid) return;
            save.mutate(
              { email_alerts: email, alert_threshold_override: value },
              {
                onSuccess: () => toast.success(t("saved")),
                onError: () => toast.error(t("failed")),
              },
            );
          }}
        >
          <label htmlFor={emailId} className="flex min-h-11 items-center gap-3 text-sm">
            <input
              id={emailId}
              type="checkbox"
              className="size-5"
              checked={email}
              onChange={(e) => setEmail(e.target.checked)}
            />
            {t("emailAlerts")}
          </label>
          <div className="flex flex-col gap-1">
            <label htmlFor={thresholdId} className="text-sm font-medium">
              {t("thresholdLabel")}
            </label>
            <input
              id={thresholdId}
              inputMode="decimal"
              className="min-h-11 w-40 rounded-md border bg-background px-3 text-sm"
              value={threshold}
              aria-invalid={invalid}
              aria-describedby={`${thresholdId}-help`}
              onChange={(e) => setThreshold(e.target.value)}
            />
            <p id={`${thresholdId}-help`} className="text-xs text-muted-foreground">
              {invalid ? t("thresholdInvalid") : t("thresholdHelp")}
            </p>
          </div>
          <div>
            <Button type="submit" disabled={save.isPending || invalid}>
              {t("save")}
            </Button>
          </div>
        </form>
      )}
    </section>
  );
}
