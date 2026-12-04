"use client";

import { ApiError, type components } from "@sg/contracts";
import { useMutation } from "@tanstack/react-query";
import { Languages } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { accessToken } from "@/hooks/use-me";
import { api } from "@/lib/api";

type TranslateOut = components["schemas"]["TranslateOut"];
type Target = "en" | "es";

/** The API refused the text because it may hold identifiers (422 phi-detected). */
function isPhiRefusal(err: unknown): boolean {
  return err instanceof ApiError && err.status === 422 && err.type.endsWith("/phi-detected");
}

/** The UI language as a translation target; the pseudo-locale counts as English. */
export function translateTarget(locale: string): Target {
  return locale === "es" ? "es" : "en";
}

/**
 * A free-text note with an on-demand Translate button (SG-27). The original note always stays
 * on screen as the record; a translation is shown below it, labeled as machine translation.
 * The API guards the text for identifiers before it leaves, and answers `unavailable` when
 * NVIDIA NIM is not configured.
 */
export function TranslatedNote({ departmentId, text }: { departmentId: string; text: string }) {
  const t = useTranslations("translate");
  const target = translateTarget(useLocale());
  const [open, setOpen] = useState(false);
  const m = useMutation({
    mutationFn: async (): Promise<TranslateOut> => {
      const { data } = await api(accessToken).POST("/v1/agents/translate", {
        body: { department_id: departmentId, text, target },
      });
      if (!data) throw new Error("empty translation");
      return data;
    },
  });

  function toggle() {
    if (open) return setOpen(false);
    setOpen(true);
    if (!m.data && !m.isPending) m.mutate();
  }

  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm">{text}</p>
      <div>
        <Button
          variant="ghost"
          size="sm"
          className="min-h-11 px-2"
          aria-expanded={open}
          onClick={toggle}
        >
          <Languages aria-hidden className="size-4" />
          {open ? t("hide") : t("button")}
        </Button>
      </div>
      {open ? (
        <div className="rounded-md border bg-muted/40 px-3 py-2 text-sm" aria-live="polite">
          {m.isPending ? (
            <p className="text-muted-foreground">{t("working")}</p>
          ) : m.isError ? (
            <p role="alert">{isPhiRefusal(m.error) ? t("blocked") : t("failed")}</p>
          ) : m.data?.source === "llm" ? (
            <>
              <p lang={target}>{m.data.text}</p>
              <p className="mt-1 text-13 text-muted-foreground">{t("notice")}</p>
            </>
          ) : (
            <p className="text-muted-foreground">{t("unavailable")}</p>
          )}
        </div>
      ) : null}
    </div>
  );
}
