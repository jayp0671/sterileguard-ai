# Restore runbook: encrypted backups (SG-30 Part C)

The nightly workflow (`.github/workflows/nightly.yml`, job `backup`) dumps staging (and prod once
it exists) with `pg_dump --format=custom` (schemas `public` and `auth`) and pipes the dump
straight into `age`, so only ciphertext is ever written. The file is kept as a workflow
artifact for 7 days. Only the age **public** key is in GitHub; the private key stays offline with
Jay (and one backup copy with a second teammate). Without the private key nobody, including
GitHub, can read a backup.

Restores go into a **local** database only. `sg db restore` refuses any hosted URL. Restoring
into staging or prod is a separate, manual decision with a human reviewer.

## One-time setup (Jay, about 5 minutes)

1. Install age: `winget install FiloSottile.age` (Windows) or `brew install age` (Mac).
2. Make the key pair on your own machine, outside the repo:

   ```powershell
   age-keygen -o $HOME\.sterileguard\backup-key.txt
   ```

   It prints `Public key: age1...`. Keep `backup-key.txt` private (password manager or an
   encrypted drive). Never commit it, paste it in chat, or upload it to CI.
3. GitHub, repo **Settings > Secrets and variables > Actions > Variables > New repository
   variable**: name `BACKUP_AGE_RECIPIENT`, value the `age1...` public key.
4. The backup job also needs the secret `SUPABASE_DB_URL_STAGING` (already set for keepalive)
   and, later, `SUPABASE_DB_URL_PROD`.

## Restore drill (do once, then after any backup change)

Needs Docker Desktop running (local Supabase stack), `age`, and PostgreSQL 17 client tools
(`pg_restore`; on Windows the EDB installer's "Command Line Tools" option is enough).

1. Download the newest artifact: GitHub **Actions > nightly > latest run > Artifacts >
   backup-staging-...**, or

   ```powershell
   gh run download --name backup-staging-<run_id> --dir $HOME\Downloads\sg-backup
   ```

2. Start a clean local database: `pnpm exec supabase start`, then `uv run sg db reset`.
3. Restore and compare row counts with staging:

   ```powershell
   uv run sg db restore $HOME\Downloads\sg-backup\sg-staging-<stamp>.dump.age --identity $HOME\.sterileguard\backup-key.txt --verify-against staging
   ```

   `--verify-against` counts the rows of every `public` table in both databases and lists the
   tables that differ. Counts only: no rows are printed. Rows written to staging after the
   backup was taken show up as small differences; rerun right after a fresh nightly to compare.
4. Record the result below, then `uv run sg db reset` to wipe the restored copy (it may contain
   real rows from staging; it must not stay on a laptop).

## Drill log

| Date | Backup | Restored into | Tables | Mismatches | By |
| --- | --- | --- | --- | --- | --- |
| not yet run | | | | | |

## If something goes wrong

- `age: no identity matched any of the recipients`: the backup was made with another public
  key. Check the `BACKUP_AGE_RECIPIENT` variable against your key file's public key
  (`age-keygen -y backup-key.txt`).
- `pg_restore: error: unsupported version`: install PostgreSQL 17 client tools; Supabase runs
  Postgres 17.
- Warnings about roles or extensions that already exist are expected on a Supabase stack; the
  row-count check is what decides the drill.
