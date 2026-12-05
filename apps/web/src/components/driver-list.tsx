import { ArrowDown, ArrowUp } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { cn } from "@/lib/utils";

export type Driver = { sentence: string; hours: number };

/**
 * SHAP drivers in plain language. Each row has a sentence and a signed bar around a center
 * axis: right adds overtime (warning), left removes it (good). An arrow icon and the printed
 * value carry the direction too, so color is never the only cue.
 */
export function DriverList({ drivers, className }: { drivers: Driver[]; className?: string }) {
  const t = useTranslations("forecastDrivers");
  const format = useFormatter();
  const max = Math.max(0.1, ...drivers.map((d) => Math.abs(d.hours)));
  return (
    <ul className={cn("flex flex-col divide-y rounded-lg border bg-card", className)}>
      {drivers.map((d) => {
        const up = d.hours >= 0;
        return (
          <li
            key={d.sentence}
            className="grid grid-cols-1 gap-2 px-4 py-3 sm:grid-cols-[1fr_12rem_4.5rem] sm:items-center"
          >
            <span className="text-sm">{d.sentence}</span>
            <span className="relative h-2 rounded-full bg-muted" aria-hidden>
              <span className="absolute -inset-y-1 start-1/2 w-px bg-border" />
              <span
                className={cn(
                  "absolute inset-y-0 rounded-full",
                  up ? "start-1/2 bg-status-warning" : "end-1/2 bg-status-good",
                )}
                style={{ width: `${(Math.abs(d.hours) / max) * 50}%` }}
              />
            </span>
            <span
              // SG-32: "+3.1 h" keeps its order in right-to-left locales.
              dir="ltr"
              className={cn(
                "tabular inline-flex items-center justify-end gap-1 text-sm",
                up ? "text-status-warning" : "text-status-good",
              )}
            >
              {up ? (
                <ArrowUp className="size-3.5" aria-hidden />
              ) : (
                <ArrowDown className="size-3.5" aria-hidden />
              )}
              {up ? "+" : "−"}
              {format.number(Math.abs(d.hours), {
                minimumFractionDigits: 1,
                maximumFractionDigits: 1,
              })}{" "}
              h<span className="sr-only"> {up ? t("moreOvertime") : t("lessOvertime")}</span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}
