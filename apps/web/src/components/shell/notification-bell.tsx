"use client";

import { Bell } from "lucide-react";
import Link from "next/link";
import { useFormatter, useNow, useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { type NotificationItem, useMarkRead, useNotifications } from "@/hooks/use-notifications";
import { cn } from "@/lib/utils";

/** Where each kind of notification leads. */
export function notificationHref(n: NotificationItem): string {
  switch (n.type) {
    case "high_overtime":
      return "/app";
    case "shift_awaiting_approval":
      return "/app/history";
    case "import_committed":
      return "/app/imports";
    case "model_candidate":
      return "/app/model";
  }
}

/** One line of text per notification, from ids, dates and numbers in its payload. */
export function useNotificationText() {
  const t = useTranslations("notifications.types");
  const format = useFormatter();
  const day = (value: unknown) =>
    typeof value === "string"
      ? format.dateTime(new Date(`${value}T12:00:00`), { dateStyle: "medium" })
      : "";
  return (n: NotificationItem): string => {
    const p = n.payload ?? {};
    switch (n.type) {
      case "high_overtime":
        return t("high_overtime", {
          date: day(p.target_date),
          hours: format.number(Number(p.ot_p50 ?? 0), { maximumFractionDigits: 1 }),
        });
      case "shift_awaiting_approval":
        return t("shift_awaiting_approval", { date: day(p.shift_date) });
      case "import_committed":
        return t("import_committed");
      case "model_candidate":
        return t("model_candidate", { version: String(p.version ?? "") });
    }
  };
}

export function NotificationBell() {
  const t = useTranslations("notifications");
  const format = useFormatter();
  const now = useNow({ updateInterval: 60_000 });
  const q = useNotifications(10);
  const mark = useMarkRead();
  const text = useNotificationText();
  const unread = q.data?.unread ?? 0;
  const items = q.data?.items ?? [];
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="relative size-11"
          // The badge shows the same number the name reads, never a capped "9+" or "99+" (axe
          // label-content-name-mismatch: "9+" with "12 unread", then "99+" with "100 unread",
          // failed the app pages on staging).
          aria-label={`${t("bell")}. ${t("unreadCount", { count: unread })}`}
        >
          <Bell />
          {unread > 0 ? (
            <span
              aria-hidden
              className="tabular absolute end-1.5 top-1.5 min-w-4 rounded-full bg-primary px-1 text-center text-[0.65rem] leading-4 text-primary-foreground"
            >
              {format.number(unread)}
            </span>
          ) : null}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80">
        <div className="flex items-center justify-between gap-2 pe-1">
          <DropdownMenuLabel>{t("bell")}</DropdownMenuLabel>
          {unread > 0 ? (
            <Button
              variant="link"
              size="sm"
              className="h-auto px-1"
              onClick={() => mark.mutate({ all: true })}
            >
              {t("markAllRead")}
            </Button>
          ) : null}
        </div>
        <DropdownMenuSeparator />
        {q.isError ? (
          <p className="px-2 py-3 text-sm text-muted-foreground">{t("loadFailed")}</p>
        ) : items.length === 0 ? (
          <p className="px-2 py-3 text-sm text-muted-foreground">{t("empty")}</p>
        ) : (
          items.map((n) => (
            <DropdownMenuItem key={n.id} asChild>
              <Link
                href={notificationHref(n)}
                onClick={() => (n.read_at ? undefined : mark.mutate({ ids: [n.id] }))}
                className="flex flex-col items-start gap-0.5"
              >
                <span className={cn("text-sm", !n.read_at && "font-medium")}>
                  {!n.read_at ? <span className="sr-only">{t("unread")} </span> : null}
                  {text(n)}
                </span>
                <span className="text-xs text-muted-foreground">
                  {format.relativeTime(new Date(n.created_at), now)}
                </span>
              </Link>
            </DropdownMenuItem>
          ))
        )}
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link href="/app/notifications">{t("viewAll")}</Link>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
