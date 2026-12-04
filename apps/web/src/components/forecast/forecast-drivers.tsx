"use client";

import { HelpCircle } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { type Driver, DriverList } from "@/components/driver-list";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import type { DriverOut } from "@/hooks/use-forecast";

/**
 * API drivers -> translated sentences (drivers.<feature>.<pos|neg>), default English fallback.
 * Numbers are formatted for the locale; word values (weekday, academic event, yes/no) are
 * translated through driverValues.
 */
export function useDriverSentences(drivers: DriverOut[]): Driver[] {
  const t = useTranslations("drivers");
  const tv = useTranslations("driverValues");
  const format = useFormatter();
  return drivers.map((d) => {
    const key = d.text_key.replace(/^drivers\./, "");
    const params: Record<string, string | number> = {};
    for (const [name, raw] of Object.entries(d.text_params as Record<string, unknown>)) {
      if (typeof raw === "number") {
        // `value` feeds plural rules, so it stays a number; hours are shown with one decimal.
        params[name] =
          name === "hours"
            ? format.number(raw, { minimumFractionDigits: 0, maximumFractionDigits: 1 })
            : raw;
      } else {
        const text = String(raw ?? "");
        params[name] = tv.has(text) ? tv(text) : text;
      }
    }
    return {
      sentence: t.has(key) ? t(key, params) : d.default_text,
      hours: d.contribution_hours,
    };
  });
}

/** Top drivers of tomorrow's estimate, the "other factors" remainder last. */
export function ForecastDrivers({ drivers }: { drivers: DriverOut[] }) {
  const t = useTranslations("forecastDrivers");
  const sentences = useDriverSentences(drivers);
  return (
    <section aria-labelledby="drivers-heading" className="flex flex-col gap-3">
      <div className="flex items-end justify-between gap-3">
        <div>
          <h2 id="drivers-heading" className="engraved">
            {t("heading")}
          </h2>
          <p className="text-13 text-muted-foreground">{t("subheading")}</p>
        </div>
        <WhyDrawer />
      </div>
      <DriverList drivers={sentences} />
    </section>
  );
}

export function WhyDrawer() {
  const t = useTranslations("forecastDrivers");
  return (
    <Sheet>
      <SheetTrigger asChild>
        <Button variant="ghost" size="sm" className="min-h-11 shrink-0">
          <HelpCircle aria-hidden />
          {t("why")}
        </Button>
      </SheetTrigger>
      <SheetContent side="right" className="flex flex-col gap-4">
        <SheetHeader>
          <SheetTitle>{t("why")}</SheetTitle>
          <SheetDescription>{t("howCalculated")}</SheetDescription>
        </SheetHeader>
        <div className="flex flex-col gap-3 px-4 text-sm">
          <p>{t("whyBody1")}</p>
          <p>{t("whyBody2")}</p>
        </div>
      </SheetContent>
    </Sheet>
  );
}
