"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense, useState } from "react";
import { AuthCard, FormError } from "@/components/auth/auth-card";
import { OAuthButtons } from "@/components/auth/oauth-buttons";
import { Turnstile } from "@/components/auth/turnstile";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { postAuthEvent } from "@/lib/auth/audit";
import { safeNext } from "@/lib/auth/route-guard";
import { markSessionStarted } from "@/lib/auth/session";
import { createClient } from "@/lib/supabase/client";

const REASONS = ["idle", "expired", "link", "uninvited", "oauth"] as const;

function SignInForm() {
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const t = useTranslations("auth");
  const reasonKey = REASONS.find((r) => r === params.get("reason"));
  const reason = reasonKey ? t(`reason.${reasonKey}`) : undefined;
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [captcha, setCaptcha] = useState<string | null>(null);
  const [resetKey, setResetKey] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!captcha) return setError(t("captchaRequired"));
    setBusy(true);
    setError(null);
    const supabase = createClient();
    const { error: err } = await supabase.auth.signInWithPassword({
      email,
      password,
      options: { captchaToken: captcha },
    });
    setResetKey((k) => k + 1);
    if (err) {
      setBusy(false);
      await postAuthEvent("sign_in_failure");
      return setError(t("signInFailed"));
    }
    markSessionStarted();
    const { data } = await supabase.auth.mfa.getAuthenticatorAssuranceLevel();
    const target = data?.nextLevel === "aal2" ? "/mfa/challenge" : "/mfa/enroll";
    router.replace(`${target}?next=${encodeURIComponent(next)}`);
  }

  return (
    <AuthCard title={t("signInTitle")} description={t("signInDescription")}>
      {reason ? (
        <p role="status" className="text-sm">
          {reason}
        </p>
      ) : null}
      <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
        <div className="flex flex-col gap-2">
          <Label htmlFor="email">{t("email")}</Label>
          <Input
            id="email"
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>
        <div className="flex flex-col gap-2">
          <Label htmlFor="password">{t("password")}</Label>
          <Input
            id="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <Turnstile onToken={setCaptcha} resetKey={resetKey} />
        <FormError message={error} />
        <Button type="submit" disabled={busy}>
          {busy ? t("signingIn") : t("signIn")}
        </Button>
      </form>
      <OAuthButtons next={next} />
      <nav className="flex justify-between text-sm">
        <Link href="/magic-link" className="underline">
          {t("magicLinkTitle")}
        </Link>
        <Link href="/reset-password" className="underline">
          {t("forgotPassword")}
        </Link>
      </nav>
    </AuthCard>
  );
}

export default function SignInPage() {
  return (
    <Suspense>
      <SignInForm />
    </Suspense>
  );
}
