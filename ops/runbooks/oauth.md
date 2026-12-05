# Microsoft and Google sign-in (SG-32 Part C)

The code is ready. The buttons stay hidden until the step for each provider below is done and
`NEXT_PUBLIC_OAUTH_PROVIDERS` names that provider. Every step uses Jay's accounts and
dashboards, and all of them are free.

## What the code does

- **Sign-in page:** "Continue with Microsoft" and "Continue with Google", shown only for the
  providers listed in `NEXT_PUBLIC_OAUTH_PROVIDERS` (`azure`, `google`, comma-separated).
- **`/auth/callback`:** exchanges the code for a session, then checks the invite.
  - **Still invite-only.** Sign-ups stay off in Supabase, so an account Supabase does not know
    is refused there. The person sees "Your account hasn't been invited." If sign-ups were ever
    turned on, `public.is_invited()` (migration 0019) still catches it: without a membership or
    an open invite, the session is ended and the same message is shown.
  - **Still TOTP.** An OAuth session is aal1, so the callback sends the person to
    `/mfa/challenge`, or to `/mfa/enroll` if they have no authenticator yet. The proxy blocks
    every `/app` page until aal2. Invites become memberships at aal2, as before
    (`accept_pending_invites()`).
- **12-hour limit:** the callback sets `sg_session_started_at`, as the password and link
  sign-ins do.

## 1. Microsoft (Entra ID, Supabase provider "Azure")

1. Go to https://entra.microsoft.com, then App registrations, then New registration.
   - Name: `SterileGuard AI (staging)`
   - Supported account types: "Accounts in any organizational directory and personal Microsoft
     accounts" (or single tenant, for one hospital only)
   - Redirect URI, type Web: `https://<staging-project-ref>.supabase.co/auth/v1/callback`
2. Under Certificates & secrets, create a New client secret. Copy the **Value**, not the ID.
3. Under API permissions, check that Microsoft Graph has `email`, `openid` and `profile`
   (delegated). Add any that are missing.
4. Open Supabase (staging), then Authentication, then Sign In / Providers, then Azure, and enable it:
   - Application (client) ID: from the app's Overview page
   - Secret value: from step 2
   - Azure Tenant URL: leave blank for multi-tenant, or `https://login.microsoftonline.com/<tenant-id>`
5. Microsoft can return an unverified email. Leave Supabase's default email verification on.

## 2. Google

1. Go to https://console.cloud.google.com, then APIs & Services.
   - On the OAuth consent screen, set External, the app name, and your support email. Scopes:
     `openid`, `email`, `profile`. While the app is in Testing, add the test users.
   - Under Credentials, create credentials, then OAuth client ID:
     - Application type: Web
     - Authorized redirect URI: `https://<staging-project-ref>.supabase.co/auth/v1/callback`
2. Open Supabase (staging), then Authentication, then Sign In / Providers, then Google. Enable
   it and paste the client ID and client secret.

## 3. Supabase URL configuration (once)

Open Authentication, then URL Configuration. Check that the redirect allowlist has every web
origin with `/**`:
`https://sterileguard-ai.vercel.app/**`, `http://localhost:3000/**` and the Vercel previews.
The app sends people to `<origin>/auth/callback?next=...`, so it must be allowed.

Leave **Allow new users to sign up** **off**. That setting is what keeps OAuth invite-only.

## 4. Turn the buttons on

Vercel, project `sterileguard-ai`, Settings, Environment Variables (Preview and Production):

```
NEXT_PUBLIC_OAUTH_PROVIDERS=azure,google
```

Redeploy. Locally, add the same line to `.env`.

## 5. Check it on staging

1. Invite a test address you own (Admin, then Users and invites). Accept the invite email,
   set a password and enrol TOTP, the usual way.
2. Sign out. Choose "Continue with Microsoft" (or Google) and use the same email. You should
   reach the TOTP challenge, then `/app`. Supabase links the new identity to the existing user
   because the email matches and is verified.
3. Sign out. Try an account that was never invited. You should land on `/sign-in` with "Your
   account hasn't been invited."
4. In Supabase, open Authentication, then Users: there should be no new user from step 3.

**Known limit:** a person who chooses Microsoft or Google *before* accepting their email invite
has no Supabase user yet, so they are refused like an uninvited one. They should accept the
invite email first. Supabase automatically links an OAuth identity only to an existing user
with the same verified email.

## Production

Do steps 1 to 4 again against the production Supabase project, with its own app registrations
and client secrets. Never reuse staging secrets.
