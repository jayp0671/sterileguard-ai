"use client";

import { ApiError } from "@sg/contracts";
import { Check, CloudOff, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { OUTBOX_SYNCED_EVENT, type OutboxSynced } from "@/components/shell/offline-sync";
import { PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useSaveShift, useTransition } from "@/hooks/use-shifts";
import { enqueue, remove as removeQueued } from "@/lib/offline-outbox";
import { planFields, useFieldText } from "@/lib/plan-fields";
import {
  clearDraft,
  draftBody,
  draftOvertime,
  emptyDraft,
  hoursPast,
  loadDraft,
  type ShiftDraft,
  saveDraft,
} from "@/lib/shift-log";
import { useFormats } from "@/lib/use-formats";
import { cn } from "@/lib/utils";

const STEPS = ["date", "overtime", "after", "review"] as const;
const LEADS = ["supervisor", "dept_admin"];
const SERVER_SAVE_MS = 1500;

function todayIso(timeZone = "America/New_York"): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

function problemText(err: unknown, offline: string): string {
  if (err instanceof ApiError) return err.detail ?? err.title;
  return offline;
}

export function ShiftForm({ departmentId, roles }: { departmentId: string; roles: string[] }) {
  const router = useRouter();
  const t = useTranslations("shiftLog");
  const ft = useFieldText();
  const f = useFormats();
  const offline = t("offline");
  const canBackfill = roles.some((r) => LEADS.includes(r));
  const today = todayIso();
  const [d, setD] = useState<ShiftDraft>(() => loadDraft(departmentId) ?? emptyDraft(today));
  const [restored] = useState(() => loadDraft(departmentId) !== null);
  const save = useSaveShift(departmentId);
  const transition = useTransition(departmentId);
  const [serverState, setServerState] = useState<"idle" | "saved" | "offline" | "error">("idle");
  const [error, setError] = useState<string | null>(null);
  const update = (patch: Partial<ShiftDraft>) =>
    setD((cur) => ({ ...cur, ...patch, savedAt: new Date().toISOString() }));

  const backfillFields = useMemo(
    () => planFields().filter((f) => f.kind === "int" && f.tier <= 2),
    [],
  );
  const overtime = draftOvertime(d);

  // A draft queued while offline got its server id: later edits update that shift.
  useEffect(() => {
    const onSynced = (e: Event) => {
      const { departmentId: dept, shiftDate, id } = (e as CustomEvent<OutboxSynced>).detail;
      if (dept !== departmentId) return;
      setServerState("saved");
      serverId.current ??= id;
      setD((cur) => (cur.serverId || cur.shiftDate !== shiftDate ? cur : { ...cur, serverId: id }));
    };
    window.addEventListener(OUTBOX_SYNCED_EVENT, onSynced);
    return () => window.removeEventListener(OUTBOX_SYNCED_EVENT, onSynced);
  }, [departmentId]);

  // Every change is kept in this browser at once.
  useEffect(() => saveDraft(departmentId, d), [departmentId, d]);

  // ...and on the server shortly after, once there is an overtime value. A backfill waits for
  // the review step: its plan is created together with the first save.
  // Submit waits for a save in flight and cancels one not yet sent: otherwise both created the
  // shift and the second answered "already logged" (SG-26 journey 3 on webkit).
  const saving = useRef(false);
  // Screen readers: after Next, Back or a step button, focus moves to the new step's heading.
  const stepHeading = useRef<HTMLHeadingElement>(null);
  const shownStep = useRef<number | null>(null);
  const inFlight = useRef<Promise<string | null> | null>(null);
  // The latest server id: a save timer set before the first save answered still sees the old
  // draft, and created the shift a second time ("already logged", final walkthrough).
  const serverId = useRef<string | null>(d.serverId);
  const [submitting, setSubmitting] = useState(false);
  const pending = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    if (overtime === null || d.backfill || !d.savedAt) return;
    const timer = setTimeout(() => {
      pending.current = null;
      if (saving.current) return;
      saving.current = true;
      let settle: (id: string | null) => void = () => {};
      inFlight.current = new Promise((resolve) => {
        settle = resolve;
      });
      save.mutate(
        { id: d.serverId ?? serverId.current, shiftDate: d.shiftDate, fields: draftBody(d) },
        {
          onSuccess: (s) => {
            settle(s.id);
            serverId.current = s.id;
            setServerState("saved");
            setError(null);
            if (!d.serverId) setD((cur) => ({ ...cur, serverId: s.id }));
          },
          onError: (err) => {
            settle(null);
            setServerState(err instanceof ApiError ? "error" : "offline");
            if (err instanceof ApiError) setError(problemText(err, offline));
            // SG-32 Part B: no connection. Queue this version; OfflineSync sends it when the
            // device is back online, with an Idempotency-Key.
            else
              void enqueue({
                departmentId,
                shiftId: d.serverId ?? serverId.current,
                shiftDate: d.shiftDate,
                fields: draftBody(d),
              });
          },
          onSettled: () => {
            saving.current = false;
            inFlight.current = null;
          },
        },
      );
    }, SERVER_SAVE_MS);
    pending.current = timer;
    return () => clearTimeout(timer);
  }, [d.savedAt]);

  const stepValid = [
    d.shiftDate !== "" && d.shiftDate <= today,
    overtime !== null,
    true,
    !d.backfill || backfillFields.filter((f) => f.required).every((f) => d.plan[f.name]),
  ];

  async function submit() {
    setError(null);
    setSubmitting(true);
    if (pending.current) clearTimeout(pending.current);
    pending.current = null;
    const autosaved = inFlight.current ? await inFlight.current : null;
    saving.current = true;
    try {
      const plan = d.backfill
        ? Object.fromEntries(
            Object.entries(d.plan)
              .filter(([, v]) => v !== "")
              .map(([k, v]) => [k, Number(v)]),
          )
        : null;
      const saved = await save.mutateAsync({
        id: d.serverId ?? serverId.current ?? autosaved,
        shiftDate: d.shiftDate,
        fields: draftBody(d),
        plan,
      });
      await transition.mutateAsync({ id: saved.id, action: "submit" });
      clearDraft(departmentId);
      await removeQueued(departmentId);
      toast.success(t("submitted"));
      router.push(`/app/history?shift=${saved.id}`);
    } catch (err) {
      setError(problemText(err, offline));
    } finally {
      saving.current = false;
      setSubmitting(false);
    }
  }

  useEffect(() => {
    if (shownStep.current !== null && shownStep.current !== d.step) stepHeading.current?.focus();
    shownStep.current = d.step;
  }, [d.step]);

  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-6">
      <PageHeader eyebrow={t("eyebrow")} title={t("title")} description={t("description")} />

      <ol className="grid grid-cols-4 gap-2" aria-label={t("steps")}>
        {STEPS.map((step, i) => (
          <li key={step}>
            <button
              type="button"
              onClick={() =>
                i <= d.step || stepValid.slice(0, i).every(Boolean) ? update({ step: i }) : null
              }
              aria-current={i === d.step ? "step" : undefined}
              className={cn(
                "flex min-h-11 w-full flex-col items-start gap-1 border-t-2 pt-2 text-start text-13",
                i === d.step
                  ? "border-primary text-foreground"
                  : i < d.step
                    ? "border-primary/40 text-muted-foreground"
                    : "border-border text-muted-foreground",
              )}
            >
              <span className="tabular">{t("step", { n: i + 1 })}</span>
              <span className="font-medium">{t(`stepNames.${step}`)}</span>
            </button>
          </li>
        ))}
      </ol>

      {restored && d.step === 0 && d.savedAt ? (
        <p className="rounded-md border bg-accent px-3 py-2 text-sm">{t("restored")}</p>
      ) : null}

      <section className="flex flex-col gap-5 rounded-lg border bg-card p-4 sm:p-6">
        <h2 ref={stepHeading} tabIndex={-1} className="sr-only">
          {t("step", { n: d.step + 1 })}: {t(`stepNames.${STEPS[d.step]}`)}
        </h2>
        {d.step === 0 ? (
          <div className="flex flex-col gap-4">
            <div className="flex flex-col gap-2">
              <Label htmlFor="shift-date">{t("shiftDate")}</Label>
              <Input
                id="shift-date"
                type="date"
                max={today}
                value={d.shiftDate}
                disabled={Boolean(d.serverId)}
                onChange={(e) => update({ shiftDate: e.target.value })}
                className="h-12 max-w-xs text-base"
              />
              <p className="text-13 text-muted-foreground">
                {d.serverId ? t("dateLocked") : t("dateHint")}
              </p>
            </div>
            {canBackfill ? (
              <label className="flex min-h-11 items-start gap-3 text-sm">
                <input
                  type="checkbox"
                  className="mt-1 size-5"
                  checked={d.backfill}
                  disabled={Boolean(d.serverId)}
                  onChange={(e) => update({ backfill: e.target.checked })}
                />
                <span>
                  <span className="font-medium">{t("backfill")}</span>
                  <span className="block text-muted-foreground">{t("backfillHint")}</span>
                </span>
              </label>
            ) : null}
          </div>
        ) : null}

        {d.step === 1 ? <OvertimeStep d={d} update={update} total={overtime} /> : null}

        {d.step === 2 ? (
          <div className="grid gap-4 sm:grid-cols-3">
            <NumberField
              id="emergency"
              label={t("emergency")}
              value={d.emergency}
              onChange={(v) => update({ emergency: v })}
            />
            <NumberField
              id="returned"
              label={t("returned")}
              value={d.returnedUnused}
              onChange={(v) => update({ returnedUnused: v })}
            />
            <NumberField
              id="downtime"
              label={t("downtime")}
              value={d.downtime}
              onChange={(v) => update({ downtime: v })}
            />
            <p className="text-13 text-muted-foreground sm:col-span-3">{t("afterHint")}</p>
          </div>
        ) : null}

        {d.step === 3 ? (
          <div className="flex flex-col gap-5">
            {d.backfill ? (
              <fieldset className="flex flex-col gap-3">
                <legend className="engraved mb-2">{t("thatDaysPlan")}</legend>
                <div className="grid gap-3 sm:grid-cols-2">
                  {backfillFields.map((field) => (
                    <NumberField
                      key={field.name}
                      id={`plan-${field.name}`}
                      label={
                        field.required
                          ? ft.label(field.name, field.label)
                          : t("optional", { label: ft.label(field.name, field.label) })
                      }
                      value={d.plan[field.name] ?? ""}
                      onChange={(v) => update({ plan: { ...d.plan, [field.name]: v } })}
                    />
                  ))}
                </div>
              </fieldset>
            ) : null}
            <div className="flex flex-col gap-2">
              <Label htmlFor="notes">{t("notes")}</Label>
              <p id="notes-warning" className="text-sm font-medium text-status-warning">
                {t("notesWarning")}
              </p>
              <Textarea
                id="notes"
                aria-describedby="notes-warning"
                maxLength={500}
                rows={4}
                value={d.notes}
                onChange={(e) => update({ notes: e.target.value })}
                className="text-base"
              />
            </div>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 rounded-md border bg-muted/40 p-3 text-sm">
              <dt className="text-muted-foreground">{t("review.date")}</dt>
              <dd className="tabular">{d.shiftDate}</dd>
              <dt className="text-muted-foreground">{t("review.overtime")}</dt>
              <dd className="tabular">
                {overtime === null ? "–" : t("hoursValue", { hours: f.number(overtime) })}
              </dd>
              <dt className="text-muted-foreground">{t("review.emergency")}</dt>
              <dd className="tabular">{d.emergency || "–"}</dd>
              <dt className="text-muted-foreground">{t("review.returned")}</dt>
              <dd className="tabular">{d.returnedUnused || "–"}</dd>
              <dt className="text-muted-foreground">{t("review.downtime")}</dt>
              <dd className="tabular">
                {d.downtime ? t("minutesValue", { minutes: d.downtime }) : "–"}
              </dd>
            </dl>
          </div>
        ) : null}

        {error ? (
          <p role="alert" className="text-sm text-destructive">
            {error.includes("/app/history?shift=")
              ? `${error.slice(0, error.indexOf("/app/history")).replace(/[:\s]+$/, "")}.`
              : error}
            {error.includes("/app/history?shift=") ? (
              <>
                {" "}
                <Link className="underline" href={error.slice(error.indexOf("/app/history"))}>
                  {t("openIt")}
                </Link>
              </>
            ) : null}
          </p>
        ) : null}

        <div className="flex flex-wrap items-center gap-2 border-t pt-4">
          <span className="text-13 text-muted-foreground" aria-live="polite">
            {serverState === "saved" ? (
              <span className="inline-flex items-center gap-1">
                <Check className="size-4" aria-hidden /> {t("draftSaved")}
              </span>
            ) : serverState === "offline" ? (
              <span className="inline-flex items-center gap-1">
                <CloudOff className="size-4" aria-hidden /> {t("willSync")}
              </span>
            ) : d.backfill ? (
              t("deviceUntilSubmit")
            ) : null}
          </span>
          <div className="ms-auto flex gap-2">
            {d.step > 0 ? (
              <Button
                variant="outline"
                className="min-h-11"
                onClick={() => update({ step: d.step - 1 })}
              >
                {t("back")}
              </Button>
            ) : null}
            {d.step < STEPS.length - 1 ? (
              <Button
                className="min-h-11"
                disabled={!stepValid[d.step]}
                onClick={() => update({ step: d.step + 1 })}
              >
                {t("next")}
              </Button>
            ) : (
              <Button
                className="min-h-11"
                disabled={!stepValid.every(Boolean) || submitting}
                onClick={() => void submit()}
              >
                {submitting ? t("submitting") : t("submit")}
              </Button>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}

function NumberField({
  id,
  label,
  value,
  onChange,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (v: string) => void;
}) {
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id}>{label}</Label>
      <Input
        id={id}
        inputMode="numeric"
        type="number"
        min={0}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-12 text-base"
      />
    </div>
  );
}

function OvertimeStep({
  d,
  update,
  total,
}: {
  d: ShiftDraft;
  update: (p: Partial<ShiftDraft>) => void;
  total: number | null;
}) {
  const t = useTranslations("shiftLog");
  const f = useFormats();
  return (
    <div className="flex flex-col gap-4">
      <div role="radiogroup" aria-label={t("howToEnter")} className="flex flex-wrap gap-2">
        {(
          [
            ["total", t("modeTotal")],
            ["helper", t("modeHelper")],
          ] as const
        ).map(([mode, label]) => (
          <Button
            key={mode}
            role="radio"
            aria-checked={d.otMode === mode}
            variant={d.otMode === mode ? "default" : "outline"}
            className="min-h-11"
            onClick={() => update({ otMode: mode })}
          >
            {label}
          </Button>
        ))}
      </div>

      {d.otMode === "total" ? (
        <div className="flex flex-col gap-2">
          <Label htmlFor="ot-total">{t("otTotal")}</Label>
          <Input
            id="ot-total"
            inputMode="decimal"
            type="number"
            min={0}
            max={60}
            step={0.25}
            value={d.otTotal}
            onChange={(e) => update({ otTotal: e.target.value })}
            className="h-12 max-w-xs text-base"
          />
          <p className="text-13 text-muted-foreground">{t("otTotalHint")}</p>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <p className="text-sm text-muted-foreground">{t("helperHint")}</p>
          <ul className="flex flex-col gap-2">
            {d.endTimes.map((end, i) => {
              const h = hoursPast(end);
              return (
                <li key={i} className="flex items-center gap-2">
                  <Label htmlFor={`end-${i}`} className="w-20 shrink-0 text-13">
                    {t("leftAt")}
                  </Label>
                  <Input
                    id={`end-${i}`}
                    type="time"
                    value={end}
                    onChange={(e) =>
                      update({
                        endTimes: d.endTimes.map((x, j) => (j === i ? e.target.value : x)),
                      })
                    }
                    className="h-12 w-36 text-base"
                  />
                  <span className="tabular w-16 text-sm">
                    {end && h !== null
                      ? t("hoursValue", { hours: f.number(Math.round(h * 100) / 100) })
                      : ""}
                  </span>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-11"
                    aria-label={t("removeRow", { n: i + 1 })}
                    disabled={d.endTimes.length === 1}
                    onClick={() => update({ endTimes: d.endTimes.filter((_, j) => j !== i) })}
                  >
                    <Trash2 aria-hidden />
                  </Button>
                </li>
              );
            })}
          </ul>
          <Button
            variant="outline"
            className="min-h-11 self-start"
            onClick={() => update({ endTimes: [...d.endTimes, ""] })}
          >
            <Plus aria-hidden /> {t("addPerson")}
          </Button>
        </div>
      )}
      <p className="text-base" aria-live="polite">
        {t("totalOvertime")}{" "}
        <span className="tabular text-lg font-medium">
          {total === null ? "–" : t("hoursValue", { hours: f.number(total) })}
        </span>
      </p>
    </div>
  );
}
