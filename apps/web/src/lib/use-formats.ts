import { useFormatter } from "next-intl";
import { useMemo } from "react";

/**
 * Locale-aware formatting through next-intl (SG-27). The global time zone is the department's
 * (America/New_York, set in src/i18n/request.ts), so dates read the same on every device.
 */

/** A workday (YYYY-MM-DD) as a Date at noon UTC: the same calendar day in New York. */
export function workdayDate(iso: string): Date {
  return new Date(`${iso}T12:00:00Z`);
}

export function useFormats() {
  const format = useFormatter();
  return useMemo(() => formats(format), [format]);
}

function formats(format: ReturnType<typeof useFormatter>) {
  return {
    /** Hours and other one-decimal values: 17.4 (en), 17,4 (es). */
    hours: (v: number, digits = 1) =>
      format.number(v, { minimumFractionDigits: digits, maximumFractionDigits: digits }),
    number: (v: number) => format.number(v),
    percent: (v: number, digits = 0) =>
      format.number(v, { style: "percent", maximumFractionDigits: digits }),
    /** "Thursday, November 5". */
    longDate: (iso: string) =>
      format.dateTime(workdayDate(iso), { weekday: "long", month: "long", day: "numeric" }),
    /** "Nov 5". */
    shortDate: (iso: string) =>
      format.dateTime(workdayDate(iso), { month: "short", day: "numeric" }),
    /** "Thu, Nov 5, 2026". */
    mediumDate: (iso: string) =>
      format.dateTime(workdayDate(iso), {
        weekday: "short",
        month: "short",
        day: "numeric",
        year: "numeric",
      }),
    /** A timestamp in the department time zone: "Nov 5, 2026, 6:42 PM". */
    dateTime: (iso: string) =>
      format.dateTime(new Date(iso), { dateStyle: "medium", timeStyle: "short" }),
    /** A wall-clock "HH:MM" as "7:00 AM" (en) or "7:00" (es). */
    clock: (hhmm: string) => {
      const [h = "0", m = "0"] = hhmm.split(":");
      return format.dateTime(new Date(Date.UTC(2000, 0, 1, Number(h), Number(m))), {
        hour: "numeric",
        minute: "2-digit",
        timeZone: "UTC",
      });
    },
    relative: (iso: string) => format.relativeTime(new Date(iso)),
  };
}
