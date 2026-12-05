"use client";

import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { useId, useState } from "react";
import { LocaleOptions, useSwitchLocale } from "@/components/language-switcher";
import { Button } from "@/components/ui/button";
import { useMe } from "@/hooks/use-me";
import { isLocale } from "@/i18n/config";
import { signOut } from "@/lib/auth/session";

export default function SettingsPage() {
  const [busy, setBusy] = useState(false);
  const t = useTranslations("settings");
  const tl = useTranslations("language");
  const locale = useLocale();
  const me = useMe();
  const { switchTo, pending } = useSwitchLocale(me.data?.id);
  const selectId = useId();
  return (
    <main className="mx-auto max-w-2xl px-4 py-12">
      <h1 className="text-2xl font-semibold">{t("title")}</h1>
      <section aria-labelledby="language" className="mt-8 flex flex-col gap-3">
        <h2 id="language" className="font-medium">
          {t("language")}
        </h2>
        <label htmlFor={selectId} className="text-sm text-muted-foreground">
          {t("languageHelp")}
        </label>
        <select
          id={selectId}
          value={isLocale(locale) ? locale : "en"}
          disabled={pending}
          onChange={(e) => {
            if (isLocale(e.target.value)) switchTo(e.target.value);
          }}
          className="min-h-11 w-56 rounded-md border bg-background px-3 text-sm"
        >
          <LocaleOptions />
        </select>
        <p className="text-xs text-muted-foreground">{tl("machineNote")}</p>
      </section>
      <section aria-labelledby="notifications" className="mt-8 flex flex-col gap-3">
        <h2 id="notifications" className="font-medium">
          {t("notifications")}
        </h2>
        <p className="text-sm text-muted-foreground">{t("notificationsHelp")}</p>
        <Link href="/app/notifications" className="text-sm underline underline-offset-4">
          {t("notificationsLink")}
        </Link>
      </section>
      <section aria-labelledby="sessions" className="mt-8 flex flex-col gap-3">
        <h2 id="sessions" className="font-medium">
          {t("sessions")}
        </h2>
        <p className="text-sm text-muted-foreground">{t("sessionsHelp")}</p>
        <div className="flex gap-3">
          <Button variant="secondary" onClick={() => void signOut("user")}>
            {t("signOut")}
          </Button>
          <Button
            variant="destructive"
            disabled={busy}
            onClick={() => {
              setBusy(true);
              void signOut("user", "global");
            }}
          >
            {t("signOutAll")}
          </Button>
        </div>
      </section>
    </main>
  );
}
