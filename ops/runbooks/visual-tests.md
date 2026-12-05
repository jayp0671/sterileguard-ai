# Visual regression tests (SG-31 Part C)

Screens: `/app/style`, Forecast (`/app`), Plan (`/app/plan`), Scenarios (`/app/scenarios`) and
Notifications (`/app/notifications`), each in light, dark, the `xx` pseudo-locale and Arabic
right to left (`--rtl ar`, which CI always passes; the `rtl-*` baselines). Arabic is a partial
machine-translated draft (ADR-0019), so untranslated strings show in English inside the mirrored
layout; the set checks direction, alignment and mirrored icons. The app is built against a mock Supabase and API (`apps/web/e2e/visual/mock-backend.ts`,
fixtures in `fixtures.ts`, typed against the API contract), so no account, key or network is
needed. The clock is fixed to the evening before the target date. A screen fails when more than
0.1% of its pixels change.

## Run

```powershell
uv run sg test visual
```

This writes the pseudo-locale, builds the web app with both public URLs pointing at the mock,
starts `next start` on port 3200 and compares. `--no-build` reuses the last build.

## Baselines

Baselines live in `apps/web/e2e/visual/__screenshots__/linux/` and are made in CI so fonts and
anti-aliasing match the runner:

1. Add the `visual-baseline` label to the PR. The visual workflow runs with `--update` and uploads
   the `visual-baselines` artifact.
2. Download and commit it:

```powershell
gh run download <run-id> -n visual-baselines -D apps/web/e2e/visual/__screenshots__
```

3. Remove the label and push. The next run compares against the committed screenshots.

Review the new PNGs in the PR diff before merging: a baseline change is a design change.
Locally on Windows or macOS, `sg test visual --update` writes baselines under `win32/` or
`darwin/` for your own comparisons; those folders are not committed.

## When a screen fails

Download the `visual-diffs` artifact: each failure has the expected, actual and diff images. A
real regression gets fixed in the code; an intended change gets new baselines through the label.
