"use client";

import { ApiError } from "@sg/contracts";
import {
  CheckCheck,
  CircleCheck,
  CircleX,
  Download,
  History,
  Minus,
  PencilLine,
} from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useCallback, useMemo, useState } from "react";
import { toast } from "sonner";
import { ReauthDialog } from "@/components/auth/reauth-dialog";
import { DataTable, dataTableColumns } from "@/components/data-table";
import { EmptyState, ErrorState, PageHeader } from "@/components/states";
import { TranslatedNote } from "@/components/translated-note";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import {
  exportShiftsCsv,
  type ShiftFilters,
  type ShiftOut,
  type ShiftStatus,
  useShift,
  useShifts,
  useTransition,
} from "@/hooks/use-shifts";
import { saveBlob } from "@/lib/save-blob";
import { useFormats } from "@/lib/use-formats";

const LEADS = ["supervisor", "dept_admin"];
const ROLES = ["technician", "supervisor", "dept_admin", "data_steward", "platform_admin"];

/** One-decimal hours ("–" when missing) and the signed error, in the user's locale. */
function useHourText() {
  const { hours } = useFormats();
  return useMemo(
    () => ({
      h: (v: number | null | undefined) => (v === null || v === undefined ? "–" : hours(v)),
      signed: (v: number | null | undefined) =>
        v === null || v === undefined ? "–" : `${v > 0 ? "+" : ""}${hours(v)}`,
    }),
    [hours],
  );
}

/** Role names (roles.<role>), "–" for none or unknown. */
export function useRoleLabel() {
  const t = useTranslations("roles");
  return useCallback(
    (role: string | null | undefined) => (role && ROLES.includes(role) ? t(role) : "–"),
    [t],
  );
}

function isoDaysAgo(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

type Row = ShiftOut & { select: string; actions: string };

export function ShiftHistory({ departmentId, roles }: { departmentId: string; roles: string[] }) {
  const t = useTranslations("shiftHistory");
  const tc = useTranslations("common");
  const roleLabel = useRoleLabel();
  const { h, signed } = useHourText();
  const isLead = roles.some((r) => LEADS.includes(r));
  const isAdmin = roles.includes("dept_admin");
  const router = useRouter();
  const params = useSearchParams();
  const [filters, setFilters] = useState<ShiftFilters>({ from: isoDaysAgo(60) });
  const shifts = useShifts(departmentId, filters);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [confirmBulk, setConfirmBulk] = useState(false);
  // The rows being confirmed, kept while the dialog closes (it read "Approve 0 shifts?").
  const [confirming, setConfirming] = useState<string[]>([]);
  const [reauth, setReauth] = useState(false);
  const open = params.get("shift");
  const setOpen = (id: string | null) =>
    router.replace(id ? `/app/history?shift=${id}` : "/app/history", { scroll: false });
  const transition = useTransition(departmentId);

  const data: Row[] = useMemo(
    () => (shifts.data ?? []).map((s) => ({ ...s, select: s.id, actions: s.id })),
    [shifts.data],
  );
  const approvable = data.filter((s) => s.status === "submitted");
  const toggle = (id: string) =>
    setSelected((cur) => {
      const next = new Set(cur);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const columns = useMemo(() => {
    const col = dataTableColumns<Row>();
    return col.columns([
      ...(isLead
        ? [
            col.accessor("select", {
              header: t("col.select"),
              enableSorting: false,
              cell: (c) =>
                c.row.original.status === "submitted" ? (
                  <input
                    type="checkbox"
                    className="size-5"
                    aria-label={t("selectDay", { date: c.row.original.shift_date })}
                    checked={selected.has(c.row.original.id)}
                    onChange={() => toggle(c.row.original.id)}
                  />
                ) : null,
            }),
          ]
        : []),
      col.accessor("shift_date", {
        header: t("col.date"),
        cell: (c) => <span className="whitespace-nowrap">{c.getValue()}</span>,
      }),
      col.accessor("ot_labor_hours", {
        header: t("col.overtime"),
        meta: { numeric: true },
        cell: (c) => h(c.getValue()),
      }),
      col.accessor((r) => r.forecast?.ot_p50 ?? null, {
        id: "predicted",
        header: t("col.predicted"),
        meta: { numeric: true },
        cell: (c) => h(c.getValue()),
      }),
      col.accessor("error", {
        header: t("col.error"),
        meta: { numeric: true },
        cell: (c) => signed(c.getValue()),
      }),
      col.accessor(
        (r) =>
          r.inside_range === null || r.inside_range === undefined
            ? ""
            : r.inside_range
              ? "yes"
              : "no",
        {
          id: "inside",
          header: t("col.inRange"),
          cell: (c) => <RangeIcon inside={c.row.original.inside_range} />,
        },
      ),
      col.accessor("status", {
        header: t("col.status"),
        cell: (c) => (
          <span className="inline-flex items-center gap-1.5">
            <Badge variant={c.getValue() === "approved" ? "default" : "secondary"}>
              {t(`status.${c.getValue()}`)}
            </Badge>
            {c.row.original.source === "simulated" ? (
              <span className="text-13 text-muted-foreground">{t("simulated")}</span>
            ) : null}
          </span>
        ),
      }),
      col.accessor((r) => roleLabel(r.author_role), {
        id: "author",
        header: t("col.loggedBy"),
      }),
      col.accessor("actions", {
        header: t("col.details"),
        enableSorting: false,
        cell: (c) => (
          <Button
            variant="ghost"
            className="min-h-11"
            onClick={() => setOpen(c.row.original.id)}
            aria-label={t("detailsFor", { date: c.row.original.shift_date })}
          >
            {t("open")}
          </Button>
        ),
      }),
    ]);
  }, [isLead, selected, t, h, signed, roleLabel]);

  async function approveSelected() {
    const ids = confirming;
    const results = await Promise.allSettled(
      ids.map((id) => transition.mutateAsync({ id, action: "approve" })),
    );
    const ok = results.filter((r) => r.status === "fulfilled").length;
    setSelected(new Set());
    setConfirmBulk(false);
    if (ok === ids.length) toast.success(t("approvedToast", { count: ok }));
    else toast.error(t("approvedPartial", { ok, total: ids.length }));
  }

  async function download(token: string) {
    try {
      const from = filters.from ?? isoDaysAgo(60);
      const to = filters.to ?? new Date().toISOString().slice(0, 10);
      const blob = await exportShiftsCsv(departmentId, from, to, token);
      saveBlob(blob, `shift-actuals-${from}-${to}.csv`);
    } catch (err) {
      toast.error(err instanceof ApiError ? (err.detail ?? err.title) : t("exportFailed"));
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        eyebrow={t("eyebrow")}
        title={t("title")}
        description={t("description")}
        actions={
          <>
            <Button asChild className="min-h-11">
              <Link href="/app/log">
                <PencilLine aria-hidden /> {t("logShift")}
              </Link>
            </Button>
            {isLead ? (
              <Button variant="outline" className="min-h-11" onClick={() => setReauth(true)}>
                <Download aria-hidden /> {t("exportCsv")}
              </Button>
            ) : null}
          </>
        }
      />

      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <Label htmlFor="f-status">{t("col.status")}</Label>
          <select
            id="f-status"
            className="h-11 rounded-md border bg-card px-3 text-sm"
            value={filters.status ?? ""}
            onChange={(e) =>
              setFilters((f) => ({ ...f, status: (e.target.value || undefined) as ShiftStatus }))
            }
          >
            <option value="">{t("all")}</option>
            <option value="draft">{t("status.draft")}</option>
            <option value="submitted">{t("status.submitted")}</option>
            <option value="approved">{t("status.approved")}</option>
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <Label htmlFor="f-from">{t("from")}</Label>
          <Input
            id="f-from"
            type="date"
            className="h-11"
            value={filters.from ?? ""}
            onChange={(e) => setFilters((f) => ({ ...f, from: e.target.value || undefined }))}
          />
        </div>
        <div className="flex flex-col gap-1">
          <Label htmlFor="f-to">{t("to")}</Label>
          <Input
            id="f-to"
            type="date"
            className="h-11"
            value={filters.to ?? ""}
            onChange={(e) => setFilters((f) => ({ ...f, to: e.target.value || undefined }))}
          />
        </div>
        {isLead ? (
          <Button
            className="ms-auto min-h-11"
            disabled={selected.size === 0}
            onClick={() => {
              setConfirming([...selected]);
              setConfirmBulk(true);
            }}
          >
            <CheckCheck aria-hidden /> {t("approveSelected", { count: selected.size })}
          </Button>
        ) : null}
      </div>

      {shifts.isPending ? (
        <Skeleton className="h-96" aria-busy="true" />
      ) : shifts.isError ? (
        <ErrorState
          title={t("loadFailed")}
          detail={shifts.error instanceof ApiError ? shifts.error.detail : undefined}
          onRetry={() => void shifts.refetch()}
        />
      ) : data.length === 0 ? (
        <EmptyState icon={History} title={t("emptyTitle")} description={t("emptyDescription")} />
      ) : (
        <DataTable data={data} columns={columns} caption={t("eyebrow")} pageSize={20} />
      )}
      {isLead && approvable.length > 0 && selected.size === 0 ? (
        <p className="text-13 text-muted-foreground">
          {t("waiting", { count: approvable.length })}
        </p>
      ) : null}

      <Dialog open={confirmBulk} onOpenChange={setConfirmBulk}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("approveTitle", { count: confirming.length })}</DialogTitle>
            <DialogDescription>{t("approveDescription")}</DialogDescription>
          </DialogHeader>
          <ul className="flex flex-col gap-1 text-sm">
            {data
              .filter((s) => confirming.includes(s.id))
              .map((s) => (
                <li key={s.id} className="tabular">
                  {t("dayHours", { date: s.shift_date, hours: h(s.ot_labor_hours) })}
                </li>
              ))}
          </ul>
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline" className="min-h-11">
                {tc("cancel")}
              </Button>
            </DialogClose>
            <Button className="min-h-11" onClick={() => void approveSelected()}>
              {t("approve")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ReauthDialog
        open={reauth}
        onOpenChange={setReauth}
        action={t("reauthAction")}
        onVerified={(token) => void download(token)}
      />

      <ShiftDrawer
        departmentId={departmentId}
        id={open}
        onClose={() => setOpen(null)}
        isLead={isLead}
        isAdmin={isAdmin}
      />
    </div>
  );
}

function RangeIcon({ inside }: { inside: boolean | null | undefined }) {
  const t = useTranslations("shiftHistory");
  if (inside === null || inside === undefined)
    return (
      <span className="inline-flex items-center gap-1 text-muted-foreground">
        <Minus className="size-4" aria-hidden />
        <span className="sr-only">{t("noForecast")}</span>
      </span>
    );
  return inside ? (
    <span className="inline-flex items-center gap-1 text-status-good">
      <CircleCheck className="size-4" aria-hidden /> {t("yes")}
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 text-status-warning">
      <CircleX className="size-4" aria-hidden /> {t("no")}
    </span>
  );
}

function ShiftDrawer({
  departmentId,
  id,
  onClose,
  isLead,
  isAdmin,
}: {
  departmentId: string;
  id: string | null;
  onClose: () => void;
  isLead: boolean;
  isAdmin: boolean;
}) {
  const t = useTranslations("shiftHistory");
  const roleLabel = useRoleLabel();
  const { h, signed } = useHourText();
  const { dateTime } = useFormats();
  const shift = useShift(departmentId, id);
  const transition = useTransition(departmentId);
  const [reason, setReason] = useState("");
  const s = shift.data;
  const act = (action: "submit" | "approve" | "reopen") =>
    transition.mutate(
      { id: id ?? "", action, reason },
      {
        onSuccess: () => {
          setReason("");
          toast.success(
            action === "reopen"
              ? t("reopened")
              : action === "approve"
                ? t("status.approved")
                : t("status.submitted"),
          );
          void shift.refetch();
        },
      },
    );
  const fields: [string, string][] = s
    ? [
        [t("field.overtime"), t("hoursValue", { hours: h(s.ot_labor_hours) })],
        [
          t("field.forecast"),
          s.forecast
            ? t("forecastValue", {
                p50: h(s.forecast.ot_p50),
                p10: h(s.forecast.ot_p10),
                p90: h(s.forecast.ot_p90),
              })
            : t("noForecastDate"),
        ],
        [
          t("field.error"),
          s.error === null || s.error === undefined
            ? "–"
            : t("hoursValue", { hours: signed(s.error) }),
        ],
        [t("field.emergency"), String(s.emergency_intake_patients ?? "–")],
        [t("field.returned"), String(s.returned_unused_estimate ?? "–")],
        [
          t("field.downtime"),
          s.equipment_downtime_minutes
            ? t("minutesValue", { minutes: s.equipment_downtime_minutes })
            : "–",
        ],
        [t("col.status"), t(`status.${s.status}`)],
        [t("col.loggedBy"), roleLabel(s.author_role)],
        [t("field.source"), s.source === "real" ? t("real") : t("simulated")],
      ]
    : [];
  return (
    <Sheet open={Boolean(id)} onOpenChange={(o) => (o ? null : onClose())}>
      <SheetContent className="flex w-full flex-col gap-4 overflow-y-auto sm:max-w-md">
        <SheetHeader>
          <SheetTitle>{s ? t("shiftTitle", { date: s.shift_date }) : t("shift")}</SheetTitle>
          <SheetDescription>{t("drawerDescription")}</SheetDescription>
        </SheetHeader>
        {shift.isPending ? (
          <Skeleton className="h-64" />
        ) : s ? (
          <div className="flex flex-col gap-4 px-4 pb-6">
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
              {fields.map(([k, v]) => (
                <div key={k} className="contents">
                  <dt className="text-muted-foreground">{k}</dt>
                  <dd className="tabular">{v}</dd>
                </div>
              ))}
            </dl>
            {s.notes ? (
              <div>
                <p className="engraved">{t("notes")}</p>
                <TranslatedNote departmentId={departmentId} text={s.notes} />
              </div>
            ) : null}
            {s.reopen_reason ? (
              <p className="text-13 text-muted-foreground">
                {t("reopenedReason", { reason: s.reopen_reason })}
              </p>
            ) : null}

            <div className="flex flex-wrap gap-2">
              {s.status === "draft" && (s.mine || isLead) ? (
                <Button className="min-h-11" onClick={() => act("submit")}>
                  {t("submit")}
                </Button>
              ) : null}
              {s.status === "submitted" && isLead ? (
                <Button className="min-h-11" onClick={() => act("approve")}>
                  {t("approve")}
                </Button>
              ) : null}
            </div>
            {s.status === "approved" && isAdmin ? (
              <div className="flex flex-col gap-2 border-t pt-3">
                <Label htmlFor="reopen-reason">{t("reopenReason")}</Label>
                <Textarea
                  id="reopen-reason"
                  value={reason}
                  maxLength={500}
                  onChange={(e) => setReason(e.target.value)}
                />
                <Button
                  variant="outline"
                  className="min-h-11 self-start"
                  disabled={reason.trim().length < 3}
                  onClick={() => act("reopen")}
                >
                  {t("reopen")}
                </Button>
              </div>
            ) : null}
            {transition.isError ? (
              <p role="alert" className="text-sm text-destructive">
                {transition.error instanceof ApiError
                  ? (transition.error.detail ?? transition.error.title)
                  : t("saveFailed")}
              </p>
            ) : null}

            {s.audit ? (
              <section
                aria-labelledby="audit-heading"
                className="flex flex-col gap-2 border-t pt-3"
              >
                <h3 id="audit-heading" className="engraved">
                  {t("auditTrail")}
                </h3>
                <ol className="flex flex-col gap-2 text-13">
                  {s.audit.map((a) => (
                    <li key={`${a.occurred_at}-${a.action}`} className="rounded-md border p-2">
                      <p className="font-medium">
                        {a.action} · {dateTime(a.occurred_at)}
                      </p>
                      <ul className="text-muted-foreground">
                        {Object.entries(a.changes).map(([field, [from, to]]) => (
                          <li key={field}>
                            {t("auditChange", {
                              field,
                              from: String(from ?? "–"),
                              to: String(to ?? "–"),
                            })}
                          </li>
                        ))}
                      </ul>
                    </li>
                  ))}
                </ol>
              </section>
            ) : null}
          </div>
        ) : (
          <p className="px-4 text-sm text-muted-foreground">{t("shiftLoadFailed")}</p>
        )}
      </SheetContent>
    </Sheet>
  );
}
