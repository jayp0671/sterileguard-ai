"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense, useState } from "react";
import { AuthCard, FormError } from "@/components/auth/auth-card";
import { NewPasswordForm } from "@/components/auth/new-password-form";
import { Turnstile } from "@/components/auth/turnstile";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { createClient } from "@/lib/supabase/client";

function RequestStep() {
  const t = useTranslations("auth");
  const [email, setEmail] = useState("");
  const [captcha, setCaptcha] = useState<string | null>(null);
  const [resetKey, setResetKey] = useState(0);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!captcha) return setError(t("captchaRequired"));
    const { error: err } = await createClient().auth.resetPasswordForEmail(email, {
      captchaToken: captcha,
    });
    setResetKey((k) => k + 1);
    if (err && err.status === 429) return setError(t("tooManyRequests"));
    setSent(true);
  }

  if (sent) return <p role="status">{t("resetSent")}</p>;
  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
      <div className="flex flex-col gap-2">
        <Label htmlFor="email">{t("email")}</Label>
        <Input
          id="email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
      </div>
      <Turnstile onToken={setCaptcha} resetKey={resetKey} />
      <FormError message={error} />
      <Button type="submit">{t("sendResetLink")}</Button>
    </form>
  );
}

function ResetPassword() {
  const router = useRouter();
  const t = useTranslations("auth");
  const confirmStep = useSearchParams().get("step") === "confirm";

  async function setPassword(password: string) {
    const { error } = await createClient().auth.updateUser({ password });
    if (error) return t("resetFailed");
    router.replace("/mfa/challenge?next=%2Fapp");
    return null;
  }

  return (
    <AuthCard title={confirmStep ? t("chooseNewPassword") : t("resetTitle")}>
      {confirmStep ? (
        <NewPasswordForm submitLabel={t("updatePassword")} onSubmit={setPassword} />
      ) : (
        <RequestStep />
      )}
      <Link href="/sign-in" className="text-sm underline">
        {t("backToSignIn")}
      </Link>
    </AuthCard>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense>
      <ResetPassword />
    </Suspense>
  );
}
