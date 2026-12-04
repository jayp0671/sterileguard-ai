"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { AuthCard } from "@/components/auth/auth-card";
import { NewPasswordForm } from "@/components/auth/new-password-form";
import { markSessionStarted } from "@/lib/auth/session";
import { createClient } from "@/lib/supabase/client";

/** Reached from the invite email via /auth/confirm, which has already started a session. */
export default function AcceptInvitePage() {
  const t = useTranslations("acceptInvite");
  const router = useRouter();
  const [hasSession, setHasSession] = useState<boolean | null>(null);

  useEffect(() => {
    createClient()
      .auth.getUser()
      .then(({ data }) => setHasSession(Boolean(data.user)));
  }, []);

  async function setPassword(password: string) {
    const { error } = await createClient().auth.updateUser({ password });
    if (error) return t("failed");
    markSessionStarted();
    router.replace("/mfa/enroll?next=%2Fapp");
    return null;
  }

  return (
    <AuthCard title={t("title")} description={t("description")}>
      {hasSession === false ? (
        <p role="alert">
          {t("openFromEmail")} <Link href="/sign-in">{t("signIn")}</Link>
        </p>
      ) : (
        <NewPasswordForm submitLabel={t("setPassword")} onSubmit={setPassword} />
      )}
    </AuthCard>
  );
}
