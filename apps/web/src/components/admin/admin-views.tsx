"use client";

import { ApiError } from "@sg/contracts";
import { Download, KeyRound, Mail, Search, UserMinus } from "lucide-react";
import { useTranslations } from "next-intl";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { ReauthDialog } from "@/components/auth/reauth-dialog";
import { EmptyState, ErrorState, PageHeader } from "@/components/states";
import { StatusPill } from "@/components/status";
import { Button } from "@/components/ui/button";
import {
  Dialog,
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
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  type AuditFilters,
  type AuditRow,
  type DepartmentSettings,
  diffKeys,
  exportAudit,
  type Member,
  type Role,
  useAdminMutations,
  useAudit,
  useDeptSettings,
  useInvites,
  useMembers,
  useSaveSettings,
} from "@/hooks/use-admin";
import { useFormats } from "@/lib/use-formats";

const ROLES: Role[] = ["technician", "supervisor", "data_steward", "dept_admin"];
const ALL_ROLES = [...ROLES, "platform_admin"];
const ENTITIES = [
  "memberships",
  "invites",
  "departments",
  "shift_plans",
  "shift_actuals",
  "forecasts",
  "scenarios",
  "import_jobs",
  "datasets",
  "admin_actions",
  "policy_acceptances",
  "model_versions",
];

/** Translated role, entity and action names, and timestamps in the department time zone. */
function useAdminText() {
  const t = useTranslations("admin");
  const tr = useTranslations("roles");
  const { dateTime } = useFormats();
  return useMemo(
    () => ({
      role: (r: string) => (ALL_ROLES.includes(r) ? tr(r) : r),
      entity: (e: string | undefined) =>
        e ? (ENTITIES.includes(e) ? t(`entity.${e}`) : e.replaceAll("_", " ")) : "",
      action: (a: string | undefined) =>
        a ? (["insert", "update", "delete"].includes(a) ? t(`auditVerb.${a}`) : a) : "",
      when: (iso: string | null | undefined) => (iso ? dateTime(iso) : t("never")),
    }),
    [t, tr, dateTime],
  );
}

const errText = (err: unknown, fallback: string) =>
  err instanceof ApiError ? (err.detail ?? err.title) : fallback;

// ---------------------------------------------------------------------------------------------
// Users and invites
// ---------------------------------------------------------------------------------------------

type Pending =
  | { kind: "roles"; member: Member; roles: Role[] }
  | { kind: "remove"; member: Member }
  | { kind: "mfa"; member: Member };

export function UsersAdmin({ departmentId }: { departmentId: string }) {
  const t = useTranslations("admin");
  const tc = useTranslations("common");
  const x = useAdminText();
  const members = useMembers(departmentId);
  const invites = useInvites(departmentId);
  const m = useAdminMutations(departmentId);
  const [editing, setEditing] = useState<{ member: Member; roles: Role[] } | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [inviteOpen, setInviteOpen] = useState(false);

  async function run(p: Pending, token: string) {
    try {
      if (p.kind === "roles") {
        await m.setRoles.mutateAsync({ userId: p.member.user_id, roles: p.roles, token });
        toast.success(t("users.rolesUpdated"));
      } else if (p.kind === "remove") {
        await m.remove.mutateAsync({ userId: p.member.user_id, token });
        toast.success(t("users.removed"));
      } else {
        const out = await m.resetMfa.mutateAsync({ userId: p.member.user_id, token });
        toast.success(t("users.mfaReset", { count: out?.factors_removed ?? 0 }));
      }
    } catch (err) {
      toast.error(errText(err, t("changeFailed")));
    } finally {
      setPending(null);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        eyebrow={t("eyebrow")}
        title={t("users.title")}
        description={t("users.description")}
        actions={
          <Button className="min-h-11" onClick={() => setInviteOpen(true)}>
            <Mail aria-hidden /> {t("users.invite")}
          </Button>
        }
      />
      {members.isPending ? (
        <Skeleton className="h-48" aria-busy="true" />
      ) : members.isError ? (
        <ErrorState title={t("users.loadFailed")} onRetry={() => members.refetch()} />
      ) : (
        <Table>
          <TableCaption className="sr-only">{t("users.caption")}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead>{t("users.name")}</TableHead>
              <TableHead>{t("users.email")}</TableHead>
              <TableHead>{t("users.roles")}</TableHead>
              <TableHead>{t("users.lastSignIn")}</TableHead>
              <TableHead className="text-end">{t("users.factors")}</TableHead>
              <TableHead>{t("actions")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {members.data.map((mem) => (
              <TableRow key={mem.user_id}>
                <TableCell>{mem.display_name ?? "—"}</TableCell>
                <TableCell className="font-mono text-13">{mem.email ?? "—"}</TableCell>
                <TableCell>{mem.roles.map((r) => x.role(r)).join(", ")}</TableCell>
                <TableCell className="whitespace-nowrap">{x.when(mem.last_sign_in_at)}</TableCell>
                <TableCell className="text-end font-mono tabular-nums">
                  {mem.mfa_factors === 0 ? (
                    <StatusPill status="warning" label={t("users.none")} />
                  ) : (
                    mem.mfa_factors
                  )}
                </TableCell>
                <TableCell>
                  <div className="flex flex-wrap gap-1">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        setEditing({
                          member: mem,
                          roles: mem.roles.filter((r) => r !== "platform_admin"),
                        })
                      }
                    >
                      {t("users.changeRole")}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => setPending({ kind: "mfa", member: mem })}
                      aria-label={t("users.resetFor", { who: mem.email ?? mem.user_id })}
                    >
                      <KeyRound aria-hidden /> {t("users.reset2fa")}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setPending({ kind: "remove", member: mem })}
                      aria-label={t("users.removeWho", { who: mem.email ?? mem.user_id })}
                    >
                      <UserMinus aria-hidden />
                    </Button>
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}

      <section aria-labelledby="invites" className="flex flex-col gap-3">
        <h2 id="invites" className="engraved">
          {t("invites.title")}
        </h2>
        {invites.data?.length ? (
          <Table>
            <TableCaption className="sr-only">{t("invites.caption")}</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead>{t("users.email")}</TableHead>
                <TableHead>{t("invites.role")}</TableHead>
                <TableHead>{t("invites.status")}</TableHead>
                <TableHead>{t("invites.sent")}</TableHead>
                <TableHead>{t("actions")}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {invites.data.map((inv) => {
                const open = !inv.accepted_at && !inv.revoked_at;
                const status = inv.accepted_at
                  ? t("invites.accepted")
                  : inv.revoked_at
                    ? t("invites.revoked")
                    : new Date(inv.expires_at) < new Date()
                      ? t("invites.expired")
                      : t("invites.pending");
                return (
                  <TableRow key={inv.id}>
                    <TableCell className="font-mono text-13">{inv.email}</TableCell>
                    <TableCell>{x.role(inv.role)}</TableCell>
                    <TableCell>{status}</TableCell>
                    <TableCell className="whitespace-nowrap">{x.when(inv.created_at)}</TableCell>
                    <TableCell>
                      {open ? (
                        <div className="flex gap-1">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() =>
                              m.resend.mutate(inv.id, {
                                onSuccess: () => toast.success(t("invites.resent")),
                              })
                            }
                          >
                            {t("invites.resend")}
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() =>
                              m.revoke.mutate(inv.id, {
                                onSuccess: () => toast.success(t("invites.revokedToast")),
                              })
                            }
                          >
                            {t("invites.revoke")}
                          </Button>
                        </div>
                      ) : null}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        ) : (
          <p className="text-sm text-muted-foreground">{t("invites.empty")}</p>
        )}
      </section>

      <InviteDialog
        open={inviteOpen}
        onOpenChange={setInviteOpen}
        onInvite={(email, role) => m.invite.mutateAsync({ email, role })}
      />

      <Dialog open={editing !== null} onOpenChange={(o) => !o && setEditing(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("users.changeRole")}</DialogTitle>
            <DialogDescription>
              {editing?.member.email ?? editing?.member.user_id}
            </DialogDescription>
          </DialogHeader>
          <fieldset className="flex flex-col gap-2">
            <legend className="sr-only">{t("users.roles")}</legend>
            {ROLES.map((r) => (
              <label key={r} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="size-4"
                  checked={editing?.roles.includes(r) ?? false}
                  onChange={(e) =>
                    setEditing((cur) =>
                      cur
                        ? {
                            ...cur,
                            roles: e.target.checked
                              ? [...cur.roles, r]
                              : cur.roles.filter((x) => x !== r),
                          }
                        : cur,
                    )
                  }
                />
                {x.role(r)}
              </label>
            ))}
          </fieldset>
          <DialogFooter>
            <Button variant="outline" onClick={() => setEditing(null)}>
              {tc("back")}
            </Button>
            <Button
              disabled={!editing?.roles.length}
              onClick={() => {
                if (editing)
                  setPending({ kind: "roles", member: editing.member, roles: editing.roles });
                setEditing(null);
              }}
            >
              {t("continue")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ReauthDialog
        open={pending !== null}
        onOpenChange={(o) => !o && setPending(null)}
        action={
          pending?.kind === "mfa"
            ? t("users.reauthMfa")
            : pending?.kind === "remove"
              ? t("users.reauthRemove")
              : t("users.reauthRoles")
        }
        onVerified={(token) => pending && run(pending, token)}
      />
    </div>
  );
}

function InviteDialog({
  open,
  onOpenChange,
  onInvite,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  onInvite: (email: string, role: Role) => Promise<unknown>;
}) {
  const t = useTranslations("admin");
  const x = useAdminText();
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("technician");
  const [busy, setBusy] = useState(false);
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("invites.dialogTitle")}</DialogTitle>
          <DialogDescription>{t("invites.dialogDescription")}</DialogDescription>
        </DialogHeader>
        <form
          className="flex flex-col gap-3"
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            try {
              await onInvite(email.trim(), role);
              toast.success(t("invites.sentToast"));
              setEmail("");
              onOpenChange(false);
            } catch (err) {
              toast.error(errText(err, t("invites.failed")));
            } finally {
              setBusy(false);
            }
          }}
        >
          <div className="flex flex-col gap-1">
            <Label htmlFor="invite-email">{t("invites.workEmail")}</Label>
            <Input
              id="invite-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1">
            <Label htmlFor="invite-role">{t("invites.role")}</Label>
            <select
              id="invite-role"
              className="min-h-11 rounded-md border bg-background px-2"
              value={role}
              onChange={(e) => setRole(e.target.value as Role)}
            >
              {ROLES.map((r) => (
                <option key={r} value={r}>
                  {x.role(r)}
                </option>
              ))}
            </select>
          </div>
          <DialogFooter>
            <Button type="submit" disabled={busy}>
              {t("invites.send")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

// ---------------------------------------------------------------------------------------------
// Department settings
// ---------------------------------------------------------------------------------------------

const WINDOWS = ["morning", "aft_11", "aft_13", "aft_15"];

/** Labels are messages admin.settings.field.<key>. */
const NUMBER_FIELDS: {
  key: keyof DepartmentSettings;
  min: number;
  max: number;
  step?: number;
}[] = [
  { key: "outside_support_default", min: 0, max: 20 },
  { key: "washers", min: 0, max: 10 },
  { key: "sterilizers", min: 0, max: 10 },
  { key: "mf_cases_default", min: 0, max: 80 },
  { key: "ot_available_default", min: 0, max: 20 },
  { key: "student_clinic_sessions_default", min: 0, max: 40 },
  { key: "retention_days_drafts", min: 7, max: 365 },
];

export function SettingsAdmin({ departmentId }: { departmentId: string }) {
  const t = useTranslations("admin");
  const q = useDeptSettings(departmentId);
  if (q.isPending) return <Skeleton className="h-96" aria-busy="true" />;
  if (q.isError) return <ErrorState title={t("settings.loadFailed")} onRetry={() => q.refetch()} />;
  return <SettingsForm departmentId={departmentId} initial={q.data} />;
}

export function SettingsForm({
  departmentId,
  initial,
}: {
  departmentId: string;
  initial: DepartmentSettings;
}) {
  const t = useTranslations("admin");
  const save = useSaveSettings(departmentId);
  const [form, setForm] = useState<DepartmentSettings>(initial);
  const setWindow = (i: number, patch: Partial<DepartmentSettings["shift_windows"][number]>) =>
    setForm((f) => ({
      ...f,
      shift_windows: f.shift_windows.map((w, j) => (j === i ? { ...w, ...patch } : w)),
    }));
  return (
    <form
      className="flex flex-col gap-6"
      onSubmit={async (e) => {
        e.preventDefault();
        try {
          await save.mutateAsync(form);
          toast.success(t("settings.saved"));
        } catch (err) {
          toast.error(errText(err, t("settings.failed")));
        }
      }}
    >
      <PageHeader
        eyebrow={t("eyebrow")}
        title={t("settings.title")}
        description={t("settings.description")}
      />
      <fieldset className="flex flex-col gap-3">
        <legend className="engraved mb-2">{t("settings.windows")}</legend>
        {form.shift_windows.map((w, i) => (
          <div
            key={w.key}
            className="grid grid-cols-1 gap-2 rounded-lg border p-3 sm:grid-cols-4 sm:items-end"
          >
            <p className="font-medium">
              {WINDOWS.includes(w.key) ? t(`settings.window.${w.key}`) : w.key}
            </p>
            <Field id={`${w.key}-start`} label={t("settings.start")}>
              <Input
                id={`${w.key}-start`}
                type="time"
                value={w.start}
                onChange={(e) => setWindow(i, { start: e.target.value })}
              />
            </Field>
            <Field id={`${w.key}-end`} label={t("settings.end")}>
              <Input
                id={`${w.key}-end`}
                type="time"
                value={w.end}
                onChange={(e) => setWindow(i, { end: e.target.value })}
              />
            </Field>
            <Field id={`${w.key}-staff`} label={t("settings.defaultStaff")}>
              <Input
                id={`${w.key}-staff`}
                type="number"
                min={0}
                max={20}
                value={w.default_staff}
                onChange={(e) => setWindow(i, { default_staff: Number(e.target.value) })}
              />
            </Field>
          </div>
        ))}
      </fieldset>
      <fieldset className="grid gap-3 sm:grid-cols-2">
        <legend className="engraved mb-2">{t("settings.capacity")}</legend>
        {NUMBER_FIELDS.map((f) => (
          <Field key={f.key} id={f.key} label={t(`settings.field.${f.key}`)}>
            <Input
              id={f.key}
              type="number"
              min={f.min}
              max={f.max}
              value={Number(form[f.key] ?? 0)}
              onChange={(e) => setForm((cur) => ({ ...cur, [f.key]: Number(e.target.value) }))}
            />
          </Field>
        ))}
        <Field id="outside_support_until" label={t("settings.field.outside_support_until")}>
          <Input
            id="outside_support_until"
            type="time"
            value={form.outside_support_until}
            onChange={(e) => setForm((cur) => ({ ...cur, outside_support_until: e.target.value }))}
          />
        </Field>
        <Field id="alert_threshold_hours" label={t("settings.field.alert_threshold_hours")}>
          <Input
            id="alert_threshold_hours"
            type="number"
            min={0}
            max={60}
            step={0.5}
            value={form.alert_threshold_hours ?? ""}
            onChange={(e) =>
              setForm((cur) => ({
                ...cur,
                alert_threshold_hours: e.target.value === "" ? null : Number(e.target.value),
              }))
            }
          />
        </Field>
      </fieldset>
      <div>
        <Button type="submit" className="min-h-11" disabled={save.isPending}>
          {t("settings.save")}
        </Button>
      </div>
    </form>
  );
}

function Field({ id, label, children }: { id: string; label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <Label htmlFor={id}>{label}</Label>
      {children}
    </div>
  );
}

// ---------------------------------------------------------------------------------------------
// Audit log
// ---------------------------------------------------------------------------------------------

export function AuditAdmin({ departmentId }: { departmentId: string }) {
  const t = useTranslations("admin");
  const x = useAdminText();
  const [draft, setDraft] = useState<AuditFilters>({});
  const [filters, setFilters] = useState<AuditFilters>({});
  const [cursors, setCursors] = useState<(number | null)[]>([null]);
  const q = useAudit(departmentId, filters, cursors[cursors.length - 1] ?? null);
  const [open, setOpen] = useState<AuditRow | null>(null);
  const [reauth, setReauth] = useState(false);

  async function doExport(token: string) {
    try {
      const blob = await exportAudit(departmentId, filters, token);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "audit-log.csv";
      a.click();
      URL.revokeObjectURL(url);
      toast.success(t("audit.exported"));
    } catch (err) {
      toast.error(errText(err, t("audit.exportFailed")));
    }
  }

  const clean = (f: AuditFilters): AuditFilters =>
    Object.fromEntries(Object.entries(f).filter(([, v]) => v)) as AuditFilters;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        eyebrow={t("eyebrow")}
        title={t("audit.title")}
        description={t("audit.description")}
        actions={
          <Button variant="outline" className="min-h-11" onClick={() => setReauth(true)}>
            <Download aria-hidden /> {t("audit.export")}
          </Button>
        }
      />
      <form
        className="grid gap-3 sm:grid-cols-5 sm:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          setFilters(clean(draft));
          setCursors([null]);
        }}
      >
        <Field id="audit-from" label={t("audit.from")}>
          <Input
            id="audit-from"
            type="date"
            value={draft.from ?? ""}
            onChange={(e) => setDraft({ ...draft, from: e.target.value })}
          />
        </Field>
        <Field id="audit-to" label={t("audit.to")}>
          <Input
            id="audit-to"
            type="date"
            value={draft.to ?? ""}
            onChange={(e) => setDraft({ ...draft, to: e.target.value })}
          />
        </Field>
        <Field id="audit-action" label={t("audit.action")}>
          <select
            id="audit-action"
            className="min-h-11 rounded-md border bg-background px-2"
            value={draft.action ?? ""}
            onChange={(e) =>
              setDraft({
                ...draft,
                action: (e.target.value || undefined) as AuditFilters["action"],
              })
            }
          >
            <option value="">{t("audit.any")}</option>
            <option value="insert">{t("auditAction.insert")}</option>
            <option value="update">{t("auditAction.update")}</option>
            <option value="delete">{t("auditAction.delete")}</option>
          </select>
        </Field>
        <Field id="audit-entity" label={t("audit.what")}>
          <select
            id="audit-entity"
            className="min-h-11 rounded-md border bg-background px-2"
            value={draft.entity ?? ""}
            onChange={(e) => setDraft({ ...draft, entity: e.target.value || undefined })}
          >
            <option value="">{t("audit.anything")}</option>
            {ENTITIES.map((e) => (
              <option key={e} value={e}>
                {x.entity(e)}
              </option>
            ))}
          </select>
        </Field>
        <div className="flex gap-2">
          <Field id="audit-actor" label={t("audit.actorId")}>
            <Input
              id="audit-actor"
              value={draft.actor ?? ""}
              placeholder={t("audit.userId")}
              onChange={(e) => setDraft({ ...draft, actor: e.target.value.trim() || undefined })}
            />
          </Field>
          <Button type="submit" className="min-h-11 self-end" aria-label={t("audit.apply")}>
            <Search aria-hidden />
          </Button>
        </div>
      </form>

      {q.isPending ? (
        <Skeleton className="h-64" aria-busy="true" />
      ) : q.isError ? (
        <ErrorState title={t("audit.loadFailed")} onRetry={() => q.refetch()} />
      ) : q.data.items.length === 0 ? (
        <EmptyState title={t("audit.empty")} />
      ) : (
        <>
          <Table>
            <TableCaption className="sr-only">{t("audit.caption")}</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead className="text-end">#</TableHead>
                <TableHead>{t("audit.when")}</TableHead>
                <TableHead>{t("audit.action")}</TableHead>
                <TableHead>{t("audit.what")}</TableHead>
                <TableHead>{t("audit.actor")}</TableHead>
                <TableHead>{t("audit.changedFields")}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {q.data.items.map((r) => (
                <TableRow key={r.id}>
                  <TableCell className="text-end font-mono tabular-nums">{r.id}</TableCell>
                  <TableCell className="whitespace-nowrap">{x.when(r.occurred_at)}</TableCell>
                  <TableCell>{x.action(r.action)}</TableCell>
                  <TableCell>{x.entity(r.entity)}</TableCell>
                  <TableCell className="font-mono text-13">
                    {r.actor_id ? r.actor_id.slice(0, 8) : t("audit.system")}
                  </TableCell>
                  <TableCell>
                    <Button size="sm" variant="ghost" onClick={() => setOpen(r)}>
                      {diffKeys(r.before, r.after).slice(0, 3).join(", ") || t("audit.view")}
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <div className="flex gap-2">
            <Button
              variant="outline"
              disabled={cursors.length <= 1}
              onClick={() => setCursors((c) => c.slice(0, -1))}
            >
              {t("audit.newer")}
            </Button>
            <Button
              variant="outline"
              disabled={!q.data.next_cursor}
              onClick={() => setCursors((c) => [...c, q.data.next_cursor ?? null])}
            >
              {t("audit.older")}
            </Button>
          </div>
        </>
      )}

      <Sheet open={open !== null} onOpenChange={(o) => !o && setOpen(null)}>
        <SheetContent className="w-full overflow-y-auto sm:max-w-xl">
          <SheetHeader>
            <SheetTitle>
              {x.entity(open?.entity)} · {x.action(open?.action)}
            </SheetTitle>
            <SheetDescription>
              {t("audit.detail", {
                when: x.when(open?.occurred_at),
                actor: open?.actor_id ?? t("audit.system"),
                request: open?.request_id ?? "—",
              })}
            </SheetDescription>
          </SheetHeader>
          {open ? <AuditDiff row={open} /> : null}
        </SheetContent>
      </Sheet>
      <ReauthDialog
        open={reauth}
        onOpenChange={setReauth}
        action={t("audit.reauth")}
        onVerified={doExport}
      />
    </div>
  );
}

export function AuditDiff({ row }: { row: AuditRow }) {
  const t = useTranslations("admin");
  const keys = diffKeys(row.before, row.after);
  const show = (v: unknown) => (v === undefined ? "—" : JSON.stringify(v));
  return (
    <div className="flex flex-col gap-2 px-4 pb-6">
      <Table>
        <TableCaption className="sr-only">{t("diff.caption")}</TableCaption>
        <TableHeader>
          <TableRow>
            <TableHead>{t("diff.field")}</TableHead>
            <TableHead>{t("diff.before")}</TableHead>
            <TableHead>{t("diff.after")}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {keys.map((k) => (
            <TableRow key={k}>
              <TableCell className="font-mono text-13">{k}</TableCell>
              <TableCell className="break-all font-mono text-13 text-status-critical">
                {show(row.before?.[k])}
              </TableCell>
              <TableCell className="break-all font-mono text-13 text-status-good">
                {show(row.after?.[k])}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {keys.length === 0 ? <p className="text-sm text-muted-foreground">{t("diff.none")}</p> : null}
    </div>
  );
}
