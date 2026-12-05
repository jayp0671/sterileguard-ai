"use client";

import { ApiError } from "@sg/contracts";
import { Lock, Minus, Plus, RotateCcw } from "lucide-react";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { ErrorState, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { type PlanOut, type PlanPut, usePlan, useSavePlan } from "@/hooks/use-plan";
import {
  fieldErrors,
  GROUPS,
  nextWorkday,
  type PlanField,
  type PlanValues,
  planFields,
  useFieldText,
} from "@/lib/plan-fields";
import { cn } from "@/lib/utils";

export const AUTOSAVE_MS = 10_000;
const FIELDS = planFields();

type PlanT = (key: string, values?: Record<string, string | number>) => string;

/** Plain-language source for a suggested value (from PlanOut.sources). */
export function describeSource(source: string | undefined, t: PlanT): string | null {
  if (!source || source === "saved" || source === "none") return null;
  if (source === "default") return t("sourceDefault");
  if (source.startsWith("settings:")) return t("sourceSetting", { name: source.slice(9) });
  if (source.startsWith("history:")) {
    const text = source.slice(8);
    return text.charAt(0).toUpperCase() + text.slice(1);
  }
  return source;
}

function SuggestedTag({ source }: { source: string }) {
  const t = useTranslations("plan");
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          type="button"
          className="rounded-sm border border-status-info-border bg-status-info-bg px-1.5 text-xs text-status-info"
        >
          {t("suggested")}
        </button>
      </TooltipTrigger>
      <TooltipContent>{source}</TooltipContent>
    </Tooltip>
  );
}

function FieldControl({
  field,
  value,
  error,
  readOnly,
  onChange,
}: {
  field: PlanField;
  value: PlanValues[string];
  error?: string;
  readOnly: boolean;
  onChange: (v: PlanValues[string]) => void;
}) {
  const t = useTranslations("plan");
  const ft = useFieldText();
  const label = ft.label(field.name, field.label);
  const unit = ft.unit(field.name, field.unit);
  const id = `plan-${field.name}`;
  const errId = `${id}-error`;
  const describedBy = error ? errId : undefined;
  if (field.kind === "bool") {
    return (
      <label htmlFor={id} className="flex min-h-11 items-center gap-3 text-sm">
        <input
          id={id}
          type="checkbox"
          className="size-5 accent-[var(--primary)]"
          checked={Boolean(value)}
          disabled={readOnly}
          onChange={(e) => onChange(e.target.checked)}
        />
        {label}
      </label>
    );
  }
  if (field.kind === "enum") {
    return (
      <select
        id={id}
        aria-invalid={Boolean(error)}
        aria-describedby={describedBy}
        className="h-11 w-full rounded-md border border-input bg-card px-3 text-sm"
        value={String(value ?? "")}
        disabled={readOnly}
        onChange={(e) => onChange(e.target.value)}
      >
        {(field.options ?? []).map((o) => (
          <option key={o} value={o}>
            {ft.option(field.name, o)}
          </option>
        ))}
      </select>
    );
  }
  const num = typeof value === "number" ? value : null;
  const step = (d: number) => {
    const next = (num ?? field.min ?? 0) + d;
    onChange(Math.min(field.max ?? next, Math.max(field.min ?? next, next)));
  };
  return (
    <div className="flex items-center gap-1">
      {readOnly ? null : (
        <Button
          type="button"
          variant="outline"
          size="icon"
          className="size-11"
          aria-label={t("decrease", { label })}
          onClick={() => step(-1)}
        >
          <Minus />
        </Button>
      )}
      <Input
        id={id}
        inputMode="numeric"
        className="tabular h-11 w-24 text-center"
        aria-invalid={Boolean(error)}
        aria-describedby={describedBy}
        readOnly={readOnly}
        value={num ?? ""}
        onChange={(e) => {
          const raw = e.target.value.trim();
          onChange(raw === "" ? null : Number(raw));
        }}
      />
      {readOnly ? null : (
        <Button
          type="button"
          variant="outline"
          size="icon"
          className="size-11"
          aria-label={t("increase", { label })}
          onClick={() => step(1)}
        >
          <Plus />
        </Button>
      )}
      {unit ? <span className="ms-1 text-13 text-muted-foreground">{unit}</span> : null}
    </div>
  );
}

function serverErrors(err: unknown): Record<string, string> {
  if (!(err instanceof ApiError) || !err.errors) return {};
  const out: Record<string, string> = {};
  for (const e of err.errors) {
    const name = String(e.loc[e.loc.length - 1] ?? "");
    if (name) out[name] = e.msg;
  }
  return out;
}

export function PlanForm({
  departmentId,
  canEdit,
  initialDate = nextWorkday(),
}: {
  departmentId: string | undefined;
  canEdit: boolean;
  initialDate?: string;
}) {
  const t = useTranslations("plan");
  const ft = useFieldText();
  const fieldLabel = useCallback((f: PlanField) => ft.label(f.name, f.label), [ft]);
  const [date, setDate] = useState(initialDate);
  const plan = usePlan(departmentId, date);
  const save = useSavePlan();
  const [values, setValues] = useState<PlanValues>({});
  const [dirty, setDirty] = useState(false);
  const [conflict, setConflict] = useState(false);
  const keyRef = useRef<string>(crypto.randomUUID());
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const finalizing = useRef(false);

  const reset = useCallback((p: PlanOut | undefined) => {
    setValues(p ? { ...(p.values as PlanValues) } : {});
    setDirty(false);
    setConflict(false);
  }, []);

  useEffect(() => {
    reset(plan.data);
  }, [plan.data, reset]);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  const errors = useMemo(
    () => ({
      ...serverErrors(save.error),
      ...(dirty ? fieldErrors(values, ft.validate, fieldLabel) : {}),
    }),
    [values, dirty, save.error, ft.validate, fieldLabel],
  );

  const persist = useCallback(
    (status: "draft" | "final", current: PlanValues) => {
      if (!departmentId || Object.keys(fieldErrors(current)).length > 0) {
        if (status === "final") finalizing.current = false;
        return;
      }
      const body = { ...current, status } as PlanPut;
      save.mutate(
        { departmentId, date, body, idempotencyKey: keyRef.current },
        {
          onSettled: () => {
            if (status === "final") finalizing.current = false;
          },
          onSuccess: () => {
            setDirty(false);
            toast.success(status === "final" ? t("finalized") : t("draftSaved"));
          },
          onError: (err) => {
            if (err instanceof ApiError && err.status === 409) setConflict(true);
          },
        },
      );
    },
    [departmentId, date, save],
  );

  const change = (name: string, v: PlanValues[string]) => {
    const next = { ...values, [name]: v };
    setValues(next);
    setDirty(true);
    keyRef.current = crypto.randomUUID(); // a new edit is a new request
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => persist("draft", next), AUTOSAVE_MS);
  };

  const finalize = () => {
    // A double click fires twice before the disabled state renders; each would get a fresh key.
    if (finalizing.current) return;
    finalizing.current = true;
    if (timer.current) clearTimeout(timer.current);
    // Finalizing is a new request: reusing the last draft's key with status "final" is a
    // different body under the same key, which the API refuses (409).
    keyRef.current = crypto.randomUUID();
    persist("final", values);
  };

  const readOnly = !canEdit;
  const p = plan.data;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        eyebrow={
          p?.status === "final"
            ? t("eyebrowFinal")
            : p?.suggested
              ? t("eyebrowSuggested")
              : t("eyebrowDraft")
        }
        title={canEdit ? t("titleEdit") : t("titleView")}
        description={t("description")}
        actions={
          <div className="flex items-end gap-2">
            <label className="flex flex-col gap-1 text-13">
              <span className="engraved">{t("date")}</span>
              <Input
                type="date"
                className="h-11"
                value={date}
                onChange={(e) => e.target.value && setDate(e.target.value)}
              />
            </label>
            {canEdit ? (
              <Button className="h-11" onClick={finalize} disabled={save.isPending || !p}>
                {t("finalize")}
              </Button>
            ) : null}
          </div>
        }
      />
      {readOnly ? (
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <Lock className="size-4" aria-hidden /> {t("readOnly")}
        </p>
      ) : null}
      {conflict ? (
        <div
          role="alert"
          className="flex flex-wrap items-center gap-3 rounded-lg border border-status-warning-border bg-status-warning-bg p-3 text-sm text-status-warning"
        >
          {t("conflict")}
          <Button
            variant="outline"
            className="h-11"
            onClick={() => void plan.refetch().then((r) => reset(r.data))}
          >
            <RotateCcw /> {t("reload")}
          </Button>
        </div>
      ) : null}
      {plan.isPending ? (
        <div className="grid gap-4 md:grid-cols-2" aria-busy="true">
          {GROUPS.map((g) => (
            <Skeleton key={g.key} className="h-48" />
          ))}
        </div>
      ) : plan.isError ? (
        <ErrorState
          title={t("loadFailed")}
          detail={plan.error instanceof ApiError ? plan.error.detail : t("checkConnection")}
          requestId={plan.error instanceof ApiError ? plan.error.requestId : undefined}
          onRetry={() => void plan.refetch()}
        />
      ) : (
        <form
          className="grid gap-4 md:grid-cols-2"
          aria-label={t("inputs")}
          onSubmit={(e) => {
            e.preventDefault();
            finalize();
          }}
        >
          {GROUPS.map((g) => (
            <fieldset key={g.key} className="flex flex-col gap-3 rounded-lg border bg-card p-4">
              <legend className="engraved px-1">{t(`groups.${g.key}`)}</legend>
              {FIELDS.filter((f) => f.group === g.key).map((f) => {
                const source = describeSource(p?.sources?.[f.name], t);
                return (
                  <div key={f.name} className="flex flex-col gap-1">
                    {f.kind === "bool" ? null : (
                      <div className="flex items-center gap-2">
                        <label htmlFor={`plan-${f.name}`} className="text-sm font-medium">
                          {fieldLabel(f)}
                        </label>
                        {source && !dirty ? <SuggestedTag source={source} /> : null}
                      </div>
                    )}
                    <FieldControl
                      field={f}
                      value={values[f.name] ?? null}
                      error={errors[f.name]}
                      readOnly={readOnly}
                      onChange={(v) => change(f.name, v)}
                    />
                    {errors[f.name] ? (
                      <p id={`plan-${f.name}-error`} className={cn("text-13 text-status-critical")}>
                        {errors[f.name]}
                      </p>
                    ) : null}
                  </div>
                );
              })}
            </fieldset>
          ))}
        </form>
      )}
      {save.isPending ? (
        <p className="text-13 text-muted-foreground" aria-live="polite">
          {t("saving")}
        </p>
      ) : dirty && canEdit ? (
        <p className="text-13 text-muted-foreground" aria-live="polite">
          {t("unsaved", { seconds: AUTOSAVE_MS / 1000 })}
        </p>
      ) : null}
    </div>
  );
}
