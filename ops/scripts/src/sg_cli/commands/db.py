"""sg db: migrations, reset, seed, types and lint through the Supabase CLI."""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import typer

from sg_cli import core
from sg_cli.commands import relabel

app = typer.Typer(no_args_is_help=True)

SUPABASE = ["pnpm", "exec", "supabase"]
LOCAL_DB_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"
# Which variable each --env reads. Local tools never read a *_STAGING / *_PROD name, and a hosted
# URL is refused for local, so a local command can never touch the hosted database.
ENV_DB_VARS = {
    "local": "SUPABASE_DB_URL",
    "staging": "SUPABASE_DB_URL_STAGING",
    "prod": "SUPABASE_DB_URL_PROD",
}
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "host.docker.internal"}
Env = Literal["local", "staging", "prod"]


def pending_migrations(root: Path) -> list[str]:
    folder = root / "supabase" / "migrations"
    return sorted(p.name for p in folder.glob("*.sql"))


def is_local_url(url: str) -> bool:
    return (urlsplit(url).hostname or "") in LOCAL_HOSTS


def db_url(env: str) -> str:
    """Database URL for an environment, with guards against crossing local and hosted."""
    if env not in ENV_DB_VARS:
        raise typer.BadParameter("env must be local, staging or prod")
    var = ENV_DB_VARS[env]
    if env == "local":
        url = core.env_value(var) or LOCAL_DB_URL
        if not is_local_url(url):
            raise SystemExit(f"{var} must point at the local stack (127.0.0.1), not a hosted DB")
        return url
    url = core.require_env(var)[var]
    if is_local_url(url):
        raise SystemExit(f"{var} points at localhost; expected the hosted {env} database")
    return url


def redact(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.username}:***@{parts.hostname}:{parts.port}{parts.path}"


@app.command("migrate", help="Apply pending migrations to local, staging or prod.")
def migrate(
    env: str = typer.Option("local", "--env", help="local | staging | prod"),
    confirm: bool = typer.Option(False, "--confirm", help="Required for prod."),
) -> None:
    result = core.Result("db", "migrate")
    if env not in ("local", "staging", "prod"):
        raise typer.BadParameter("env must be local, staging or prod")
    result.data["env"] = env
    if env == "local":
        core.run([*SUPABASE, "migration", "up", "--local"])
    else:
        url = db_url(env)
        result.add(f"migrations in repo: {', '.join(pending_migrations(core.repo_root()))}")
        core.run([*SUPABASE, "db", "push", "--db-url", url, "--dry-run"])
        if env == "prod" and not confirm:
            result.ok = False
            result.add("prod: review the pending migrations above, then rerun with --confirm")
        else:
            core.run([*SUPABASE, "db", "push", "--db-url", url])
            result.add(f"{env} migrated")
    result.finish()


@app.command("reset", help="Local only: recreate the database from migrations and seed.")
def reset() -> None:
    result = core.Result("db", "reset")
    code, _ = core.capture([*SUPABASE, "status"])
    if code != 0 and not core.OPTIONS.dry_run:
        result.add("local Supabase is not running: start Docker, then `pnpm exec supabase start`")
        result.ok = False
    else:
        core.run([*SUPABASE, "db", "reset", "--local"])
        result.add("local database reset with migrations and seed")
    result.finish()


@app.command(
    "seed",
    help="Re-run supabase/seed.sql (synthetic demo tenancy) on local or staging; prod only with "
    "--allow-prod-demo (ADR-0020).",
)
def seed(
    env: str = typer.Option("local", "--env", help="local | staging | prod"),
    allow_prod_demo: bool = typer.Option(
        False, "--allow-prod-demo", help="Prod hosts the demo department (ADR-0020)."
    ),
) -> None:
    result = core.Result("db", "seed")
    if env == "prod" and not allow_prod_demo:
        raise typer.BadParameter("seed.sql runs on prod only with --allow-prod-demo (ADR-0020)")
    url = db_url(env)
    result.add(f"- seed {env} ({redact(url)})")
    if not core.OPTIONS.dry_run:
        import psycopg

        sql = (core.repo_root() / "supabase" / "seed.sql").read_text(encoding="utf-8")
        with psycopg.connect(url, autocommit=True, connect_timeout=15) as conn:
            conn.execute(sql.encode("utf-8"))
    result.add("seed applied (idempotent)")
    result.finish()


@app.command(
    "relabel-demo",
    help="ADR-0021: relabel app entries in the demo department as simulated (audited). Dry run "
    "in a rolled-back transaction unless --apply; --restore TAG undoes one run.",
)
def relabel_demo(
    env: str = typer.Option("local", "--env", help="local | staging | prod"),
    department: str = typer.Option(relabel.DEMO_DEPARTMENT, "--department"),
    apply: bool = typer.Option(False, "--apply", help="Commit (default: roll back)."),
    restore: str = typer.Option("", "--restore", help="Undo the run with this request tag."),
) -> None:
    result = core.Result("db", "relabel-demo")
    url = db_url(env)
    mode = "restore" if restore else ("apply" if apply else "trial (rolled back)")
    result.add(f"- {env} ({redact(url)}), department {department}, {mode}")
    if core.OPTIONS.dry_run:
        result.finish()
        return
    import psycopg

    with psycopg.connect(url, connect_timeout=15) as conn:
        if restore:
            for stmt in relabel.restore_sql():
                conn.execute(stmt, {"tag": restore})
            if apply:
                conn.commit()
            else:
                conn.rollback()
            result.add(f"restore of {restore}: {'committed' if apply else 'rolled back'}")
            result.finish()
            return
        tag = relabel.request_tag(datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"))
        out = relabel.run(conn, department, tag)
        if apply:
            conn.commit()
        else:
            conn.rollback()
    result.add(f"- request tag: {out.tag}")
    result.add(f"- data_source setting {'set' if out.setting_changed else 'already set'}")
    for table in out.deleted:
        result.add(
            f"- {table}: {len(out.relabelled[table])} relabelled {out.relabelled[table]}, "
            f"{len(out.deleted[table])} duplicates of simulated history deleted "
            f"{out.deleted[table]}"
        )
    result.add(f"- source = 'real' rows left in the department: {out.real_left}")
    result.add(f"- audit_log ids: {out.audit_ids}")
    result.add("committed" if apply else "rolled back (trial); rerun with --apply")
    if out.real_left:
        result.ok = False
    result.finish()


@app.command("types", help="Generate packages/contracts/src/db.ts from a database schema.")
def types(
    env: str = typer.Option(
        "local", "--env", help="local | staging (staging when Docker is not available)"
    ),
    check: bool = typer.Option(False, "--check", help="Fail if db.ts differs (SG-22 drift check)"),
) -> None:
    result = core.Result("db", "types")
    out = core.repo_root() / "packages" / "contracts" / "src" / "db.ts"
    if env not in ("local", "staging"):
        raise typer.BadParameter("--env must be local or staging")
    target = ["--local"] if env == "local" else ["--db-url", db_url(env)]
    # The local default includes graphql_public; name both so local and staging output match.
    cmd = [*SUPABASE, "gen", "types", "typescript", *target, "--schema", "public,graphql_public"]
    if core.OPTIONS.dry_run:
        result.add(
            "would run: supabase gen types typescript "
            + ("--local" if env == "local" else "--db-url ***")
        )
        result.finish()
        return
    # stdout only: the CLI prints progress and hints on stderr, which must not land in db.ts.
    exe = core.which(SUPABASE[0]) or SUPABASE[0]
    proc = subprocess.run(
        [exe, *cmd[1:]],
        cwd=core.repo_root(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if proc.returncode != 0:
        raise core.CommandError(["supabase", "gen", "types"], proc.returncode)
    generated = proc.stdout.rstrip() + "\n"
    rel = out.relative_to(core.repo_root())
    if check:
        current = out.read_text(encoding="utf-8") if out.exists() else ""
        result.ok = current.replace("\r\n", "\n") == generated
        result.add(f"{rel} is up to date" if result.ok else f"{rel} drifted: run sg db types")
    else:
        out.write_text(generated, encoding="utf-8", newline="\n")
        result.add(f"wrote {rel}")
    result.finish()


@app.command("lint", help="supabase db lint; fails on error-level findings.")
def lint(env: str = typer.Option("local", "--env")) -> None:
    result = core.Result("db", "lint")
    target = ["--local"] if env == "local" else ["--db-url", db_url(env)]
    code = core.run(
        [*SUPABASE, "db", "lint", *target, "--level", "warning", "--fail-on", "error"],
        check=False,
    )
    result.ok = code == 0
    result.add("lint clean" if result.ok else "lint found errors")
    result.finish()


@app.command("rls-test", help="Run the pgTAP tests in supabase/tests (local or staging).")
def rls_test(
    env: str = typer.Option("local", "--env", help="local | staging"),
    runner: str = typer.Option(
        "auto", "--runner", help="auto | cli (supabase test db, needs Docker) | python (psycopg)"
    ),
) -> None:
    """Every test file runs inside begin ... rollback, so staging is left unchanged."""
    import time

    from sg_cli.commands.testing import record

    result = core.Result("db", "rls-test")
    if env == "prod":
        raise typer.BadParameter("never run tests against prod")
    url = db_url(env)
    use_cli = runner == "cli" or (
        runner == "auto" and env == "local" and core.capture([*SUPABASE, "status"])[0] == 0
    )
    start = time.perf_counter()
    if use_cli:
        target = [] if env == "local" else ["--db-url", url]
        code = core.run([*SUPABASE, "test", "db", *target], check=False)
        counts = {"passed": int(code == 0), "failed": int(code != 0), "skipped": 0}
        result.ok = code == 0
    elif core.OPTIONS.dry_run:
        result.add(f"would run pgTAP files in supabase/tests against {redact(url)}")
        counts = {"passed": 0, "failed": 0, "skipped": 0}
    else:
        from sg_cli import pgtap

        files = pgtap.run_dir(url, core.repo_root() / "supabase" / "tests")
        for f in files:
            status = "ok" if f.ok else "FAIL"
            result.add(
                f"- {status} {f.name}: {f.passed} passed, {f.failed} failed, plan {f.planned}"
            )
            for line in f.lines:
                if line.startswith("not ok"):
                    result.add(f"    {line}")
            if f.error:
                result.add(f"    error: {core.redact_secrets(f.error)}")
        counts = {
            "passed": sum(f.passed for f in files),
            "failed": sum(f.failed + (1 if f.error else 0) for f in files),
            "skipped": 0,
        }
        result.ok = bool(files) and all(f.ok for f in files)
    if not core.OPTIONS.dry_run:
        record(f"db-{env}", counts, time.perf_counter() - start)
    result.data.update(env=env, **counts)
    result.finish()


BACKUP_SCHEMAS = ("public", "auth")


def backup_name(env: str, now: datetime | None = None) -> str:
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%MZ")
    return f"sg-{env}-{stamp}.dump.age"


def _pipe(
    first: list[str], second: list[str], out: Path | None = None, tolerate_second: bool = False
) -> int:
    """first | second, without a shell, so plain data never touches the disk. Raises on failure.

    Only the exit codes are reported: stderr can name tables, never row values. With
    tolerate_second, a failing second command is returned instead (pg_restore exits 1 on
    harmless "already exists" warnings; the row-count check decides)."""
    a_exe = core.which(first[0]) or first[0]
    b_exe = core.which(second[0]) or second[0]
    sink = out.open("wb") if out else None
    try:
        a = subprocess.Popen([a_exe, *first[1:]], stdout=subprocess.PIPE)
        b = subprocess.Popen([b_exe, *second[1:]], stdin=a.stdout, stdout=sink)
        assert a.stdout is not None
        a.stdout.close()
        b_code = b.wait()
        a_code = a.wait()
    finally:
        if sink:
            sink.close()
    if a_code or (b_code and not tolerate_second):
        if out and out.exists():
            out.unlink()
        raise SystemExit(f"{first[0]} exited {a_code}, {second[0]} exited {b_code}")
    return b_code


def table_counts(url: str) -> dict[str, int]:
    """Exact row counts of every table in public (names and counts only)."""
    import psycopg
    from psycopg import sql

    with psycopg.connect(url, autocommit=True, connect_timeout=15) as conn:
        names = [
            r[0]
            for r in conn.execute(
                "select tablename from pg_tables where schemaname = 'public' order by 1"
            ).fetchall()
        ]
        out: dict[str, int] = {}
        for name in names:
            q = sql.SQL("select count(*) from public.{}").format(sql.Identifier(name))
            row = conn.execute(q).fetchone()
            out[name] = int(row[0]) if row else 0
        return out


@app.command("backup", help="pg_dump (custom format) piped into age; writes only ciphertext.")
def backup(
    env: str = typer.Option("staging", "--env", help="staging | prod | local"),
    recipient: str = typer.Option(
        "", "--recipient", envvar="BACKUP_AGE_RECIPIENT", help="age public key (age1...)"
    ),
    out_dir: Path = typer.Option(Path("backups"), "--out", help="Folder for the .age file"),
) -> None:
    """The private key never goes to CI or the repo; only the public key encrypts here."""
    result = core.Result("db", "backup")
    if not recipient.startswith("age1"):
        raise typer.BadParameter("set --recipient or BACKUP_AGE_RECIPIENT to an age public key")
    for tool in ("pg_dump", "age"):
        if core.which(tool) is None and not core.OPTIONS.dry_run:
            raise SystemExit(f"{tool} is not installed")
    url = db_url(env)
    target = out_dir / backup_name(env)
    dump = ["pg_dump", "--format=custom", "--no-owner", "--no-privileges"]
    dump += [f"--schema={s}" for s in BACKUP_SCHEMAS] + [f"--dbname={url}"]
    enc = ["age", "--encrypt", "--recipient", recipient]
    result.data.update(env=env, file=str(target))
    if core.OPTIONS.dry_run:
        result.add(f"would run pg_dump {redact(url)} | age -r {recipient[:12]}... > {target}")
        result.finish()
        return
    out_dir.mkdir(parents=True, exist_ok=True)
    _pipe(dump, enc, target)
    result.data["bytes"] = target.stat().st_size
    result.add(f"encrypted backup of {env}: {target} ({target.stat().st_size} bytes)")
    result.finish()


@app.command("restore", help="Decrypt an age backup and pg_restore it into a LOCAL database.")
def restore(
    file: Path = typer.Argument(..., help="sg-<env>-<stamp>.dump.age"),
    identity: Path = typer.Option(..., "--identity", help="age private key file (never in git)"),
    target: str = typer.Option(
        LOCAL_DB_URL, "--target", help="Local database URL; hosted URLs are refused"
    ),
    verify: str = typer.Option(
        "", "--verify-against", help="staging | prod: compare public row counts after restore"
    ),
) -> None:
    result = core.Result("db", "restore")
    if not is_local_url(target):
        raise typer.BadParameter("restore only into a local database (127.0.0.1)")
    if not file.exists() or not identity.exists():
        raise typer.BadParameter("backup file or identity file not found")
    dec = ["age", "--decrypt", "--identity", str(identity), str(file)]
    rest = ["pg_restore", "--no-owner", "--no-privileges", "--clean", "--if-exists"]
    rest += [f"--dbname={target}"]
    if core.OPTIONS.dry_run:
        result.add(f"would run age -d {file} | pg_restore {redact(target)}")
        result.finish()
        return
    code = _pipe(dec, rest, tolerate_second=True)
    if code:
        result.add(f"pg_restore exited {code} (warnings); checking what was restored")
    restored = table_counts(target)
    result.data["tables"] = len(restored)
    result.add(f"restored {file.name} into {redact(target)}: {len(restored)} public tables")
    if verify:
        live = table_counts(db_url(verify))
        diff = {t: (live.get(t), restored.get(t)) for t in live if live.get(t) != restored.get(t)}
        result.data["mismatches"] = len(diff)
        for t, (a, b) in sorted(diff.items()):
            result.add(f"- {t}: {verify} {a}, restored {b}")
        result.ok = not diff
        result.add("row counts match" if not diff else f"{len(diff)} tables differ")
    result.finish()
