# 0022. Local Supabase auth config matches the hosted projects

- Status: accepted (Jay, 2026-12-06, docs/adr/REVIEW.md); applied in the same week (see the PR that edits supabase/config.toml)
- Date: 2026-12-05
- Deciders: coding agent (Sprint 8) drafted; Jay to decide and apply
- Ticket: SG-26 (handoff 2026-12-05 Next (1)), SG-34

## Context and problem statement

`supabase/config.toml` sets `[auth.email] enable_signup = false`. The Supabase CLI reads that
key as "email provider enabled", so every local email/password sign-in fails (422).
`e2e-local.yml` works around it by patching only the runner's copy, and by adding the hosted
invite template, which links to the app's `/auth/confirm` route. Supabase CLI 3.5 (#99, #106)
now warns that `auth.email.enable_signup` and `auth.sms.enable_signup` are deprecated, will be
removed in v4, and are replaced by `auth.email.enabled` / `auth.sms.enabled`. The hosted projects
already run what we want: the email provider on, sign-ups off (`[auth] enable_signup = false`),
TOTP, and the `/auth/confirm` invite template (`ops/runbooks/auth-settings.md`).

## Considered options

1. Keep patching the runner copy in `e2e-local.yml` (today). Local stacks for developers still
   cannot sign in with a password, and the deprecated keys break on CLI v4.
2. Commit the hosted behaviour locally with the CLI 3 keys (chosen if Jay agrees).

## Decision outcome (proposed)

Option 2. In `supabase/config.toml`:

```toml
[auth.email]
# The email provider (password, magic link, invites). Sign-ups stay off under [auth].
enabled = true          # was: enable_signup = false

[auth.sms]
enabled = false         # was: enable_signup = false

[auth.email.template.invite]
subject = "You are invited to SterileGuard AI"
content_path = "./supabase/templates/invite.html"
```

Plus `supabase/templates/invite.html` with the same link the hosted template uses:
`{{ .SiteURL }}/auth/confirm?token_hash={{ .TokenHash }}&type=invite`. Then the two patch steps
in `e2e-local.yml` are removed (its assertions that `[auth] enable_signup = false` move to a
pgTAP-free check in that workflow or are dropped).

### Consequences

- Sign-ups stay off everywhere (`[auth] enable_signup = false` is unchanged). Local password and
  invite flows behave like staging. No hosted setting changes.
- The agent's attempt to edit `config.toml` was blocked (auth settings need Jay), so this ADR is
  the whole change description. After acceptance: apply the diff, run `e2e-local.yml`, merge.

## Links

- `.github/workflows/e2e-local.yml` (the runner patch), `ops/runbooks/auth-settings.md`
- ADR-0002 era auth decisions (SG-04), #99 and #106 (CLI 3)
