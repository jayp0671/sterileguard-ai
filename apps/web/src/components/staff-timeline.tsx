import { Hand } from "lucide-react";
import { useTranslations } from "next-intl";
import { cn } from "@/lib/utils";

export type StaffWindow = { label: string; start: string; end: string; count: number };

const DAY_START = 7 * 60;
const DAY_END = 23 * 60;
const toMin = (hhmm: string) => {
  const [h = "0", m = "0"] = hhmm.split(":");
  return Number(h) * 60 + Number(m);
};
const pos = (hhmm: string) => ((toMin(hhmm) - DAY_START) / (DAY_END - DAY_START)) * 100;
// Every 4 hours: 2-hour ticks (11:00, 13:00, 15:00) overlapped when the card is narrow, as on
// the Forecast page. Window starts are still read from each track's position and label.
const HOURS = ["07:00", "11:00", "15:00", "19:00", "23:00"];

/**
 * Shift windows on a 07:00 to 23:00 scale: one track per window with its head count, the
 * outside support band, and a marker for morning staff willing to stay.
 */
export function StaffTimeline({
  windows,
  outsideSupport,
  willingToStay,
  className,
}: {
  windows: StaffWindow[];
  outsideSupport?: { count: number; start: string; end: string };
  willingToStay?: number;
  className?: string;
}) {
  const t = useTranslations("timeline");
  const tracks = [
    ...windows.map((w) => ({ ...w, kind: "window" as const })),
    ...(outsideSupport
      ? [{ label: t("outsideSupport"), ...outsideSupport, kind: "support" as const }]
      : []),
  ];
  return (
    <figure className={cn("rounded-lg border bg-card p-4", className)}>
      <figcaption className="sr-only">
        {[
          t("caption"),
          ...tracks.map((w) =>
            t("track", { label: w.label, count: w.count, start: w.start, end: w.end }),
          ),
          ...(willingToStay !== undefined ? [t("willingToStay", { count: willingToStay })] : []),
        ].join(" ")}
      </figcaption>
      <div aria-hidden className="flex flex-col gap-2">
        <div className="relative ms-28 h-5 gauge-rail">
          {HOURS.map((h) => (
            <span
              key={h}
              className="tabular absolute -translate-x-1/2 text-xs text-muted-foreground"
              style={{ left: `${pos(h)}%` }}
            >
              {h}
            </span>
          ))}
        </div>
        {tracks.map((w) => (
          <div key={w.label} className="flex items-center gap-3">
            <span className="w-25 shrink-0 truncate text-13 text-muted-foreground">{w.label}</span>
            <div className="relative h-7 flex-1 rounded-sm bg-muted/60">
              <div
                className={cn(
                  "absolute inset-y-0 flex items-center rounded-sm px-2 text-13 font-medium",
                  w.kind === "support"
                    ? "border border-dashed border-input text-foreground"
                    : "bg-primary text-primary-foreground",
                )}
                style={{ left: `${pos(w.start)}%`, width: `${pos(w.end) - pos(w.start)}%` }}
              >
                <span className="tabular">{w.count}</span>
              </div>
              {w.kind === "window" && w.start === "07:00" && willingToStay !== undefined ? (
                <span
                  className="absolute -top-1 flex h-9 items-center gap-1 border-s-2 border-status-warning ps-1 text-xs text-status-warning"
                  style={{ left: `${pos(w.end)}%` }}
                >
                  <Hand className="size-3.5" />
                  <span className="tabular">{t("stay", { count: willingToStay })}</span>
                </span>
              ) : null}
            </div>
          </div>
        ))}
      </div>
    </figure>
  );
}
