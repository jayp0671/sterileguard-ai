"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { postAuthEvent } from "@/lib/auth/audit";
import {
  callbackUrl,
  enabledProviders,
  type OAuthProvider,
  providerScopes,
} from "@/lib/auth/oauth";
import { createClient } from "@/lib/supabase/client";

const LABEL_KEY: Record<OAuthProvider, "continueWithMicrosoft" | "continueWithGoogle"> = {
  azure: "continueWithMicrosoft",
  google: "continueWithGoogle",
};

/**
 * "Continue with Microsoft / Google" (SG-32 Part C). Renders nothing until
 * NEXT_PUBLIC_OAUTH_PROVIDERS lists a provider (ops/runbooks/oauth.md). Sign-in stays
 * invite-only and TOTP stays required: see app/auth/callback/route.ts.
 */
export function OAuthButtons({
  next,
  providersEnv = process.env.NEXT_PUBLIC_OAUTH_PROVIDERS,
}: {
  next: string;
  providersEnv?: string;
}) {
  const t = useTranslations("auth");
  const providers = enabledProviders(providersEnv);
  const [busy, setBusy] = useState<OAuthProvider | null>(null);
  const [failed, setFailed] = useState(false);
  if (providers.length === 0) return null;

  async function start(provider: OAuthProvider) {
    setBusy(provider);
    setFailed(false);
    const { error } = await createClient().auth.signInWithOAuth({
      provider,
      options: {
        redirectTo: callbackUrl(window.location.origin, next),
        scopes: providerScopes(provider),
      },
    });
    if (error) {
      setBusy(null);
      setFailed(true);
      await postAuthEvent("sign_in_failure");
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-3 text-xs text-muted-foreground" aria-hidden>
        <span className="h-px flex-1 bg-border" />
        {t("or")}
        <span className="h-px flex-1 bg-border" />
      </div>
      {providers.map((p) => (
        <Button
          key={p}
          type="button"
          variant="outline"
          className="min-h-11"
          disabled={busy !== null}
          onClick={() => void start(p)}
        >
          {t(LABEL_KEY[p])}
        </Button>
      ))}
      {failed ? (
        <p role="alert" className="text-sm text-destructive">
          {t("reason.oauth")}
        </p>
      ) : null}
      <p className="text-xs text-muted-foreground">{t("oauthNote")}</p>
    </div>
  );
}
