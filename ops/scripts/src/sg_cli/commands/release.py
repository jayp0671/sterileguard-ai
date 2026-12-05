"""sg release (SG-34): preflight, read-only smoke checks, migration plan, notes, tag, rollback.

Everything here reads; nothing writes to a hosted service except `sg release tag`, which pushes a
git tag and creates a GitHub release, and only when run by a person without --dry-run. Smoke and
preflight never print a secret: a secret found in a response is reported by kind only, and env
variables are checked by name only.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
import typer

from sg_cli import core

app = typer.Typer(no_args_is_help=True)

STAGING_WEB = "https://sterileguard-ai.vercel.app"
STAGING_API = "https://sterileguard-api.onrender.com"
MODEL_VERSION_RE = re.compile(r"^\d{8}-\d{4}-[0-9a-f]+$")
TAG_RE = re.compile(r"^v\d+\.\d+\.\d+(?:-rc\.\d+)?$")
PLAN_DOC = Path("docs") / "release" / "migration-plan.md"
PLAN_BEGIN = "<!-- BEGIN GENERATED: sg release plan -->"
PLAN_END = "<!-- END GENERATED -->"

# Names `sg` itself reads from .env for each environment (names only; values never read here
# except to test presence). Hosted settings live in Vercel, Render and GitHub and are listed in
# .env.production.example for the person doing the launch.
LOCAL_NAMES = {
    "staging": ["SUPABASE_DB_URL_STAGING"],
    "prod": [
        "SUPABASE_DB_URL_PROD",
        "SUPABASE_URL_PROD",
        "SUPABASE_SERVICE_ROLE_KEY_PROD",
        "WEB_URL_PROD",
        "API_URL_PROD",
    ],
}


# ---------------------------------------------------------------------------
# Check results
# ---------------------------------------------------------------------------


@dataclass
class Check:
    name: str
    status: str  # pass | fail | warn | skip
    detail: str = ""


@dataclass
class Checks:
    items: list[Check] = field(default_factory=list)

    def add(self, name: str, ok: bool, detail: str = "", warn_only: bool = False) -> None:
        status = "pass" if ok else ("warn" if warn_only else "fail")
        self.items.append(Check(name, status, detail))

    def skip(self, name: str, detail: str) -> None:
        self.items.append(Check(name, "skip", detail))

    @property
    def ok(self) -> bool:
        return all(c.status != "fail" for c in self.items)

    def table(self) -> str:
        rows = ["| Check | Result | Detail |", "| --- | --- | --- |"]
        for c in self.items:
            detail = c.detail.replace("|", "\\|").replace("\n", " ")
            rows.append(f"| {c.name} | {c.status} | {detail} |")
        return "\n".join(rows)

    def counts(self) -> dict[str, int]:
        out = {"pass": 0, "fail": 0, "warn": 0, "skip": 0}
        for c in self.items:
            out[c.status] += 1
        return out


# ---------------------------------------------------------------------------
# Secret scan (kinds only, never the value)
# ---------------------------------------------------------------------------

_JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.(eyJ[A-Za-z0-9_-]{8,})\.[A-Za-z0-9_-]{8,}")
_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("supabase secret key", re.compile(r"sb_secret_[A-Za-z0-9_-]{16,}")),
    ("NVIDIA NIM key", re.compile(r"nvapi-[A-Za-z0-9_-]{20,}")),
    ("database URL with password", re.compile(r"postgres(?:ql)?://[^\s:/@\"']+:[^\s@\"'<]+@")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("age secret key", re.compile(r"AGE-SECRET-KEY-1[0-9A-Z]{20,}")),
    (
        "GitHub token",
        re.compile(r"\b(?:ghp|gho|ghs|ghu)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"),
    ),
    (
        "Turnstile or SMTP secret name with value",
        re.compile(r"(?:SMTP_PASSWORD|TURNSTILE_SECRET_KEY)=\S+"),
    ),
]
# Placeholders that are not secrets (docs, .env.example lines).
_PLACEHOLDER_RE = re.compile(r"<[^>]*password[^>]*>|:\*\*\*@|:password@|:postgres@127\.0\.0\.1")


def _jwt_role(segment: str) -> str | None:
    try:
        padded = segment + "=" * (-len(segment) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
    except (ValueError, json.JSONDecodeError):
        return None
    role = payload.get("role") if isinstance(payload, dict) else None
    return str(role) if role else None


def find_secrets(text: str) -> list[str]:
    """Kinds of secrets found in text. The Supabase anon key is public by design and allowed."""
    found: list[str] = []
    for match in _JWT_RE.finditer(text):
        role = _jwt_role(match.group(1))
        if role and role not in ("anon", "authenticated"):
            found.append(f"JWT with role {role}")
    for kind, pattern in _SECRET_PATTERNS:
        for match in pattern.finditer(text):
            if not _PLACEHOLDER_RE.search(match.group(0)):
                found.append(kind)
                break
    return sorted(set(found))


# ---------------------------------------------------------------------------
# Smoke (read-only HTTP)
# ---------------------------------------------------------------------------

WEB_HEADERS: dict[str, Callable[[str], bool]] = {
    "strict-transport-security": lambda v: "max-age=" in v,
    "x-content-type-options": lambda v: v.lower() == "nosniff",
    "x-frame-options": lambda v: v.upper() == "DENY",
    "referrer-policy": lambda v: bool(v),
    "permissions-policy": lambda v: "camera=()" in v,
    "content-security-policy": lambda v: "frame-ancestors 'none'" in v,
}
API_HEADERS: dict[str, Callable[[str], bool]] = {
    "strict-transport-security": lambda v: "max-age=" in v,
    "x-content-type-options": lambda v: v.lower() == "nosniff",
    "x-frame-options": lambda v: v.upper() == "DENY",
    "content-security-policy": lambda v: "default-src 'none'" in v,
}
_SCRIPT_RE = re.compile(r"""<script[^>]+src=["'](/_next/static/[^"']+\.js)["']""")


def _header_checks(
    checks: Checks, where: str, resp: httpx.Response, wanted: dict[str, Any]
) -> None:
    bad = [name for name, test in wanted.items() if not test(resp.headers.get(name, ""))]
    checks.add(
        f"{where} security headers",
        not bad,
        "missing or wrong: " + ", ".join(bad) if bad else f"{len(wanted)} headers ok",
    )


def _get(client: httpx.Client, url: str, **kw: Any) -> httpx.Response | None:
    try:
        return client.get(url, **kw)
    except httpx.HTTPError:
        return None


def wake_api(
    client: httpx.Client, api: str, wait_s: float, sleep: Callable[[float], None]
) -> httpx.Response | None:
    """GET /health until it answers 200 or wait_s passes (Render's free tier sleeps)."""
    deadline = wait_s
    waited = 0.0
    while True:
        resp = _get(client, f"{api}/health")
        if resp is not None and resp.status_code == 200:
            return resp
        if waited >= deadline:
            return resp
        sleep(10.0)
        waited += 10.0


def smoke_checks(
    client: httpx.Client,
    web: str,
    api: str,
    wake_s: float = 120.0,
    sleep: Callable[[float], None] | None = None,
    max_scripts: int = 40,
) -> Checks:
    """Every read-only check from SG-34 against one web and one API base URL."""
    import time

    checks = Checks()
    scanned: list[str] = []

    # --- web ---
    sign_in = _get(client, f"{web}/sign-in")
    ok = (
        sign_in is not None
        and sign_in.status_code == 200
        and "text/html" in sign_in.headers.get("content-type", "")
    )
    checks.add(
        "web /sign-in loads", ok, f"status {sign_in.status_code if sign_in else 'no answer'}"
    )
    if sign_in is not None:
        _header_checks(checks, "web", sign_in, WEB_HEADERS)
        checks.add(
            "web full CSP sent (report-only or enforced)",
            bool(sign_in.headers.get("content-security-policy-report-only"))
            or "script-src" in sign_in.headers.get("content-security-policy", ""),
            "ADR-0013: report-only until the nonce work",
            warn_only=True,
        )
        checks.add(
            "web hides x-powered-by", "x-powered-by" not in sign_in.headers, "", warn_only=True
        )
        scanned.append(sign_in.text)
        scripts = list(dict.fromkeys(_SCRIPT_RE.findall(sign_in.text)))[:max_scripts]
        for src in scripts:
            resp = _get(client, urljoin(web + "/", src.lstrip("/")))
            if resp is not None and resp.status_code == 200:
                scanned.append(resp.text)
        checks.add(
            "web script bundles fetched",
            bool(scripts),
            f"{len(scripts)} bundles scanned",
            warn_only=True,
        )

    guard = _get(client, f"{web}/app", follow_redirects=False)
    location = guard.headers.get("location", "") if guard is not None else ""
    checks.add(
        "web /app redirects signed-out visitors to /sign-in",
        guard is not None
        and guard.status_code in (302, 303, 307, 308)
        and urlsplit(location).path == "/sign-in",
        f"status {guard.status_code if guard else 'no answer'} -> {urlsplit(location).path or '-'}",
    )

    for path, kind in (
        ("/sw.js", "javascript"),
        ("/manifest.webmanifest", "manifest+json"),
        ("/offline", "text/html"),
        ("/trust", "text/html"),
        ("/robots.txt", "text/plain"),
    ):
        resp = _get(client, f"{web}{path}", follow_redirects=False)
        good = (
            resp is not None
            and resp.status_code == 200
            and kind in resp.headers.get("content-type", "")
        )
        detail = f"status {resp.status_code if resp else 'no answer'}"
        if good and path == "/manifest.webmanifest":
            try:
                manifest = resp.json() if resp else {}
                good = bool(manifest.get("name")) and bool(manifest.get("start_url"))
            except ValueError:
                good = False
            detail += ", name and start_url" if good else ", manifest JSON incomplete"
        checks.add(f"web {path}", good, detail)
        if resp is not None and resp.status_code == 200:
            scanned.append(resp.text)

    sec = _get(client, f"{web}/.well-known/security.txt")
    sec_ok, sec_detail = False, f"status {sec.status_code if sec else 'no answer'}"
    if sec is not None and sec.status_code == 200:
        expires = re.search(r"^Expires:\s*(\S+)", sec.text, re.M)
        contact = re.search(r"^Contact:\s*\S+", sec.text, re.M)
        try:
            when = (
                dt.datetime.fromisoformat(expires.group(1).replace("Z", "+00:00"))
                if expires
                else None
            )
        except ValueError:
            when = None
        sec_ok = bool(contact) and when is not None and when > dt.datetime.now(dt.UTC)
        stamp = expires.group(1) if expires else "missing"
        sec_detail = f"Contact {'yes' if contact else 'no'}, Expires {stamp}"
    checks.add("web /.well-known/security.txt", sec_ok, sec_detail)

    # --- API ---
    health = wake_api(client, api, wake_s, sleep or time.sleep)
    h_ok = False
    if health is not None and health.status_code == 200:
        try:
            h_ok = health.json().get("status") == "ok"
        except ValueError:
            h_ok = False
    checks.add("API /health ok", h_ok, f"status {health.status_code if health else 'no answer'}")
    if health is not None:
        _header_checks(checks, "API", health, API_HEADERS)
        scanned.append(health.text)

    ready = _get(client, f"{api}/ready")
    r_ok, r_detail = False, f"status {ready.status_code if ready else 'no answer'}"
    if ready is not None and ready.status_code == 200:
        try:
            body = ready.json()
            version = str((body.get("models") or {}).get("full", ""))
            r_ok = body.get("status") == "ready" and bool(MODEL_VERSION_RE.match(version))
            r_detail = f"{body.get('status')}, model {version or 'none'}"
        except ValueError:
            r_detail = "not JSON"
        scanned.append(ready.text)
    checks.add("API /ready with an active model", r_ok, r_detail)

    me = _get(client, f"{api}/v1/me")
    checks.add(
        "API refuses /v1/me without a token",
        me is not None and me.status_code == 401,
        f"status {me.status_code if me else 'no answer'}",
    )

    web_origin = f"{urlsplit(web).scheme}://{urlsplit(web).netloc}"
    allowed = _get(client, f"{api}/health", headers={"Origin": web_origin})
    checks.add(
        "API CORS allows the web origin",
        allowed is not None and allowed.headers.get("access-control-allow-origin") == web_origin,
        web_origin,
    )
    foreign = _get(client, f"{api}/health", headers={"Origin": "https://evil.example"})
    checks.add(
        "API CORS refuses a foreign origin",
        foreign is not None and "access-control-allow-origin" not in foreign.headers,
        "https://evil.example",
    )

    leaks = sorted({kind for text in scanned for kind in find_secrets(text)})
    checks.add(
        "no secrets in responses",
        not leaks,
        ", ".join(leaks) or f"{len(scanned)} responses scanned",
    )
    return checks


def _urls(env: str, web_url: str, api_url: str) -> tuple[str, str]:
    if env not in ("staging", "prod"):
        raise typer.BadParameter("--env must be staging or prod")
    suffix = env.upper()
    web = (
        web_url or core.env_value(f"WEB_URL_{suffix}") or (STAGING_WEB if env == "staging" else "")
    )
    api = (
        api_url or core.env_value(f"API_URL_{suffix}") or (STAGING_API if env == "staging" else "")
    )
    if not web or not api:
        raise SystemExit(
            f"set WEB_URL_{suffix} and API_URL_{suffix} in .env, or pass --web-url and --api-url"
        )
    return web.rstrip("/"), api.rstrip("/")


@app.command(
    "smoke", help="Read-only checks: pages, headers, PWA files, API health, auth, CORS, secrets."
)
def smoke(
    env: str = typer.Option("staging", "--env", help="staging | prod"),
    web_url: str = typer.Option("", "--web-url", help="Override the web base URL."),
    api_url: str = typer.Option("", "--api-url", help="Override the API base URL."),
    wake: int = typer.Option(120, "--wake", help="Seconds to wait for a sleeping API."),
    browser: bool = typer.Option(
        False, "--browser", help="Also run e2e/smoke.spec.ts in Playwright."
    ),
) -> None:
    web, api = _urls(env, web_url, api_url)
    result = core.Result("release", "smoke")
    result.data.update(env=env, web=web, api=api)
    if core.OPTIONS.dry_run:
        result.add(f"would check {web} and {api} (read-only GETs, no sign-in)")
        result.finish()
        return
    with httpx.Client(timeout=30.0, headers={"User-Agent": "sg-release-smoke"}) as client:
        checks = smoke_checks(client, web, api, wake_s=float(wake))
    result.add(f"smoke on {env}: web {web}, API {api}")
    result.add(checks.table())
    result.data["checks"] = [c.__dict__ for c in checks.items]
    result.data["counts"] = checks.counts()
    result.ok = checks.ok
    if browser and checks.ok:
        core.run(
            [
                "pnpm",
                "--filter",
                "@sg/web",
                "exec",
                "playwright",
                "test",
                "e2e/smoke.spec.ts",
                "--project=chromium",
            ],
            env={"E2E_BASE_URL": web, "SMOKE_API_URL": api},
        )
        result.add("browser smoke passed")
    counts = checks.counts()
    result.add(f"{counts['pass']} pass, {counts['warn']} warn, {counts['fail']} fail")
    result.finish()


# ---------------------------------------------------------------------------
# Migration plan
# ---------------------------------------------------------------------------

_OBJ_RE = re.compile(
    r"^\s*create\s+(?:or\s+replace\s+)?(table|function|view|type)\s+(?:if\s+not\s+exists\s+)?"
    r"(?:public\.)?([a-z_][a-z0-9_]*)",
    re.I | re.M,
)


@dataclass
class Migration:
    version: str
    name: str
    ticket: str
    summary: str
    tables: list[str]
    functions: list[str]


def read_migrations(root: Path) -> list[Migration]:
    out: list[Migration] = []
    for path in sorted((root / "supabase" / "migrations").glob("*.sql")):
        text = path.read_text(encoding="utf-8")
        version, _, rest = path.stem.partition("_")
        header: list[str] = []
        for line in text.splitlines():
            if not line.startswith("--"):
                break
            header.append(line[2:].strip())
        first = " ".join(header).split(". ")[0] if header else ""
        ticket_match = re.match(r"(SG-\d+(?: Part [A-Z])?):\s*(.*)", first)
        ticket = ticket_match.group(1) if ticket_match else ""
        summary = (ticket_match.group(2) if ticket_match else first).rstrip(".")
        tables: list[str] = []
        functions: list[str] = []
        for kind, name in _OBJ_RE.findall(text):
            target = tables if kind.lower() in ("table", "view", "type") else functions
            if name not in target:
                target.append(name)
        out.append(Migration(version, rest, ticket, summary, tables, functions))
    return out


def plan_table(migrations: Sequence[Migration]) -> str:
    rows = [
        "| # | File | Ticket | What it adds | Tables, views, types | Functions |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for i, m in enumerate(migrations, 1):
        rows.append(
            f"| {i} | `{m.version}_{m.name}.sql` | {m.ticket or '-'} | {m.summary[:140]} | "
            f"{', '.join(m.tables) or '-'} | {', '.join(m.functions) or '-'} |"
        )
    return "\n".join(rows)


def render_plan(doc: str, migrations: Sequence[Migration]) -> str:
    block = f"{PLAN_BEGIN}\n\n{plan_table(migrations)}\n\n{PLAN_END}"
    if PLAN_BEGIN in doc and PLAN_END in doc:
        head, _, tail = doc.partition(PLAN_BEGIN)
        _, _, tail = tail.partition(PLAN_END)
        return head + block + tail
    return doc.rstrip() + "\n\n" + block + "\n"


@app.command(
    "plan", help="Ordered migration plan for an empty project (docs/release/migration-plan.md)."
)
def plan(
    check: bool = typer.Option(False, "--check", help="Exit 1 if the document is stale."),
) -> None:
    root = core.repo_root()
    migrations = read_migrations(root)
    path = root / PLAN_DOC
    current = path.read_text(encoding="utf-8") if path.exists() else ""
    wanted = render_plan(current, migrations)
    result = core.Result("release", "plan")
    result.data["migrations"] = [f"{m.version}_{m.name}" for m in migrations]
    result.add(plan_table(migrations))
    if check:
        result.ok = wanted == current
        result.add("plan is current" if result.ok else f"{PLAN_DOC} is stale: run sg release plan")
    elif not core.OPTIONS.dry_run and wanted != current:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(wanted, encoding="utf-8", newline="\n")
        result.add(f"wrote {PLAN_DOC}")
    result.finish()


# ---------------------------------------------------------------------------
# Preflight
# ---------------------------------------------------------------------------


def migration_status(repo: Iterable[str], applied: Iterable[str]) -> tuple[list[str], list[str]]:
    """(pending: in the repo but not applied, unknown: applied but not in the repo)."""
    repo_set, applied_set = set(repo), set(applied)
    return sorted(repo_set - applied_set), sorted(applied_set - repo_set)


def _db_facts(url: str) -> tuple[list[str], dict[str, int]]:
    """Applied migration versions and rows with source = 'real' per table (read-only session)."""
    import psycopg

    with psycopg.connect(url, connect_timeout=20) as conn:
        conn.read_only = True
        applied: list[str] = []
        if conn.execute("select to_regclass('supabase_migrations.schema_migrations')").fetchone()[
            0
        ]:  # type: ignore[index]
            applied = [
                r[0]
                for r in conn.execute(
                    "select version from supabase_migrations.schema_migrations order by 1"
                )
            ]
        tables = [
            r[0]
            for r in conn.execute(
                "select c.table_name from information_schema.columns c "
                "join information_schema.tables t using (table_schema, table_name) "
                "where c.table_schema = 'public' and c.column_name = 'source' "
                "and t.table_type = 'BASE TABLE' order by 1"
            )
        ]
        real: dict[str, int] = {}
        for table in tables:
            row = conn.execute(
                f'select count(*) from public."{table}" where source::text = %s',
                ("real",),
            ).fetchone()
            real[table] = int(row[0]) if row else 0
    return applied, real


def _gh_json(args: Sequence[str]) -> Any:
    code, out = core.capture(["gh", *args])
    if code != 0:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


def _git(*args: str) -> str:
    code, out = core.capture(["git", *args])
    return out.strip() if code == 0 else ""


def preflight_checks(
    env: str,
    version: str,
    *,
    git: Callable[..., str] = _git,
    gh_json: Callable[[Sequence[str]], Any] = _gh_json,
    db_facts: Callable[[str], tuple[list[str], dict[str, int]]] | None = _db_facts,
    env_value: Callable[[str], str | None] = core.env_value,
    root: Path | None = None,
) -> Checks:
    root = root or core.repo_root()
    checks = Checks()

    # Version tag
    tag_ok = bool(TAG_RE.match(version))
    checks.add("version tag format", tag_ok, f"{version} (vMAJOR.MINOR.PATCH or -rc.N)")
    existing = git("tag", "--list", version)
    head = git("rev-parse", "HEAD")
    if existing:
        at = git("rev-list", "-n", "1", version)
        checks.add(
            "version tag free",
            at == head,
            f"{version} already exists at {at[:7]}" + (" (HEAD)" if at == head else ""),
        )
    else:
        checks.add("version tag free", True, f"{version} not tagged yet")

    # Git state
    main = git("rev-parse", "origin/main")
    checks.add(
        "HEAD is origin/main",
        bool(head) and head == main,
        f"HEAD {head[:7]}, origin/main {main[:7]}",
    )
    dirty = git("status", "--porcelain", "--untracked-files=no")
    checks.add("working tree clean", not dirty, "tracked changes present" if dirty else "")

    # CI on main
    runs = gh_json(
        [
            "run",
            "list",
            "--branch",
            "main",
            "--workflow",
            "ci.yml",
            "--limit",
            "5",
            "--json",
            "headSha,conclusion,status",
        ]
    )
    if runs is None:
        checks.add("CI green on main", False, "gh not available or not signed in")
    else:
        on_main = [r for r in runs if r.get("headSha") == main]
        if not on_main:
            checks.add("CI green on main", False, f"no ci.yml run for {main[:7]}")
        else:
            latest = on_main[0]
            checks.add(
                "CI green on main",
                latest.get("conclusion") == "success",
                f"{main[:7]}: {latest.get('status')} {latest.get('conclusion') or ''}".strip(),
            )

    # Env names (presence only)
    names = LOCAL_NAMES.get(env, [])
    missing = [n for n in names if not env_value(n)]
    checks.add(
        f".env names for {env}",
        not missing,
        "missing: " + ", ".join(missing) if missing else f"{len(names)} present (values not read)",
    )
    example = root / ".env.production.example"
    hosted = core.required_env_names(example) if example.exists() else []
    checks.add(
        ".env.production.example lists hosted settings",
        bool(hosted),
        f"{len(hosted)} names to set in Vercel, Render and GitHub",
    )

    # Database: migrations and real data
    repo_versions = [m.version for m in read_migrations(root)]
    db_var = {"staging": "SUPABASE_DB_URL_STAGING", "prod": "SUPABASE_DB_URL_PROD"}.get(env, "")
    url = env_value(db_var) if db_var else None
    if db_facts is None or not url:
        checks.skip(
            "migrations applied vs repo", f"{db_var or env} not set: {len(repo_versions)} in repo"
        )
        checks.skip("no source = 'real' rows", "no database URL")
    else:
        try:
            applied, real = db_facts(url)
        except Exception as exc:
            checks.add("database reachable", False, core.redact_secrets(str(exc))[:160])
        else:
            pending, unknown = migration_status(repo_versions, applied)
            checks.add(
                "migrations applied vs repo",
                not unknown,
                f"{len(applied)} applied, pending: {', '.join(pending) or 'none'}"
                + (f", unknown in DB: {', '.join(unknown)}" if unknown else ""),
            )
            if pending:
                checks.add(
                    "no pending migrations",
                    False,
                    "run sg db migrate first",
                    warn_only=env == "prod",
                )
            total = sum(real.values())
            where = ", ".join(f"{t} {n}" for t, n in real.items() if n)
            checks.add(
                "no source = 'real' rows",
                total == 0,
                where or f"{len(real)} tables with a source column checked",
            )
    return checks


@app.command(
    "preflight", help="Release gate: tag, git, CI on main, env names, migrations, no real data."
)
def preflight(
    env: str = typer.Option("staging", "--env", help="staging | prod"),
    version: str = typer.Option(
        ..., "--version", help="Tag to release, e.g. v1.0.0 or v1.0.0-rc.1"
    ),
) -> None:
    if env not in ("staging", "prod"):
        raise typer.BadParameter("--env must be staging or prod")
    result = core.Result("release", "preflight")
    result.data.update(env=env, version=version)
    if core.OPTIONS.dry_run:
        result.add(
            f"would check for {env} {version}: tag format and freedom, HEAD == origin/main, "
            f"clean tree, ci.yml green on main, .env names {', '.join(LOCAL_NAMES[env])}, "
            "migrations applied vs repo, zero source = 'real' rows (read-only session)"
        )
        result.finish()
        return
    checks = preflight_checks(env, version)
    result.add(checks.table())
    result.data["checks"] = [c.__dict__ for c in checks.items]
    result.ok = checks.ok
    counts = checks.counts()
    result.add(
        f"{counts['pass']} pass, {counts['warn']} warn, "
        f"{counts['skip']} skip, {counts['fail']} fail"
    )
    result.finish()


# ---------------------------------------------------------------------------
# Release notes, tag, rollback
# ---------------------------------------------------------------------------

_TICKET_RE = re.compile(r"\[(SG-\d+)\]")
_CONV_RE = re.compile(
    r"^(feat|fix|docs|chore|refactor|test|perf|ci|build)(?:\([^)]*\))?!?:\s*(.+)$"
)


def release_notes(version: str, subjects: Sequence[str], date: dt.date | None = None) -> str:
    """Markdown notes grouped by ticket; subjects are `git log --format=%s` lines."""
    by_ticket: dict[str, list[str]] = {}
    for subject in subjects:
        if subject.startswith("Merge ") or subject.lower().startswith("bump "):
            group = "Dependencies" if subject.lower().startswith("bump ") else ""
            if not group:
                continue
        else:
            tickets = _TICKET_RE.findall(subject)
            group = tickets[0] if tickets else "Other"
        line = _TICKET_RE.sub("", subject).strip()
        conv = _CONV_RE.match(line)
        line = conv.group(2) if conv else line
        line = re.sub(r"\s+", " ", line).strip(" -")
        by_ticket.setdefault(group, []).append(line)

    def order(key: str) -> tuple[int, int]:
        m = re.match(r"SG-(\d+)", key)
        return (0, int(m.group(1))) if m else (1, 0)

    when = (date or dt.date.today()).isoformat()
    out = [f"## {version} ({when})", ""]
    for key in sorted(by_ticket, key=order):
        out.append(f"### {key}")
        out.extend(f"- {line}" for line in by_ticket[key])
        out.append("")
    out += [
        "### Known limitations",
        "- Academic prototype with HIPAA-style safeguards; not HIPAA compliant.",
        "- Trained and evaluated on calibrated simulated data; real days were not ingested "
        "(team decision, SG-29).",
        "- Every staffing recommendation is a model estimate, not a guarantee.",
        "- Languages other than English and Spanish are machine drafts awaiting native review.",
        "- Free hosting: the API sleeps after 15 idle minutes and takes about a minute to wake.",
        "",
    ]
    return "\n".join(out)


def _subjects(since: str) -> list[str]:
    rng = f"{since}..HEAD" if since else "HEAD"
    code, out = core.capture(["git", "log", "--format=%s", rng])
    if code != 0:
        raise SystemExit(f"git log failed for {rng}")
    return [line for line in out.splitlines() if line.strip()]


def _previous_tag() -> str:
    return _git("describe", "--tags", "--abbrev=0", "--match", "v*")


@app.command("notes", help="Release notes from commit subjects, grouped by ticket.")
def notes(
    version: str = typer.Option(..., "--version"),
    since: str = typer.Option(
        "", "--since", help="Previous tag (default: the last v* tag, else all)."
    ),
    write: bool = typer.Option(False, "--write", help="Prepend to CHANGELOG.md."),
) -> None:
    result = core.Result("release", "notes")
    base = since or _previous_tag()
    body = release_notes(version, _subjects(base))
    result.add(body)
    result.data.update(version=version, since=base or "(start)")
    if write and not core.OPTIONS.dry_run:
        path = core.repo_root() / "CHANGELOG.md"
        old = path.read_text(encoding="utf-8") if path.exists() else "# Changelog\n"
        head, _, rest = old.partition("\n")
        if f"## {version} " in old:
            result.add(f"CHANGELOG.md already has {version}")
        else:
            path.write_text(f"{head}\n\n{body}\n{rest.lstrip()}", encoding="utf-8", newline="\n")
            result.add("CHANGELOG.md updated")
    result.finish()


@app.command(
    "tag", help="Run preflight, then tag HEAD and create the GitHub release (a person runs this)."
)
def tag(
    version: str = typer.Option(..., "--version"),
    env: str = typer.Option("staging", "--env", help="Which environment the preflight checks."),
    notes_file: str = typer.Option("", "--notes-file", help="Release notes (default: generated)."),
) -> None:
    result = core.Result("release", "tag")
    checks = preflight_checks(env, version)
    result.add(checks.table())
    if not checks.ok:
        result.ok = False
        result.add("preflight failed: not tagging")
        result.finish()
        return
    body = (
        Path(notes_file).read_text(encoding="utf-8")
        if notes_file
        else release_notes(version, _subjects(_previous_tag()))
    )
    notes_path = core.repo_root() / "ops" / "reports" / "release" / f"{version}-notes.md"
    notes_path.parent.mkdir(parents=True, exist_ok=True)
    notes_path.write_text(body, encoding="utf-8", newline="\n")
    pre = ["--prerelease"] if "-rc." in version else []
    core.run(["git", "tag", "-a", version, "-m", f"SterileGuard AI {version}"])
    core.run(["git", "push", "origin", f"refs/tags/{version}"])
    core.run(
        [
            "gh",
            "release",
            "create",
            version,
            "--title",
            f"SterileGuard AI {version}",
            "--notes-file",
            str(notes_path),
            *pre,
        ]
    )
    result.add(f"tagged {version} and created the GitHub release")
    result.finish()


def rollback_steps(env: str, to: str, model: str | None) -> list[str]:
    web = "the prod Vercel project" if env == "prod" else "the sterileguard-ai Vercel project"
    service = "sterileguard-api-prod" if env == "prod" else "sterileguard-api"
    steps = [
        f"Web: Vercel > {web} > Deployments > the last deployment built from {to} > ... > "
        "Promote to Production (instant; no rebuild).",
        f"API: Render > {service} > Events > the deploy of {to}'s commit > Rollback "
        "(or Manual Deploy > Deploy a specific commit).",
    ]
    if env == "prod":
        steps.append(
            "Release branch: git push --force-with-lease origin "
            f"refs/tags/{to}^{{commit}}:refs/heads/release"
        )
    steps.append(
        "Model: Model performance page > Roll back (platform admin, fresh 2FA)"
        + (f", or re-activate {model}" if model else "")
        + "; staging also: uv run sg ml rollback --env staging."
    )
    steps += [
        "Database: never edit or revert a merged migration. Write a forward fix (new migration), "
        "trial it in a rolled-back transaction, then sg db migrate.",
        f"Verify: uv run sg release smoke --env {env}; then record the rollback in "
        "ops/memory/handoff.md.",
    ]
    return steps


@app.command("rollback", help="Print the rollback steps to a previous tag; checks the tag exists.")
def rollback(
    env: str = typer.Option("prod", "--env", help="staging | prod"),
    to: str = typer.Option(
        "", "--to", help="Tag to go back to (default: the tag before the latest)."
    ),
) -> None:
    if env not in ("staging", "prod"):
        raise typer.BadParameter("--env must be staging or prod")
    result = core.Result("release", "rollback")
    tags = [t for t in _git("tag", "--list", "v*", "--sort=-creatordate").splitlines() if t]
    target = to or (tags[1] if len(tags) > 1 else (tags[0] if tags else ""))
    if not target:
        result.ok = False
        result.add("no v* tags yet: nothing to roll back to")
        result.finish()
        return
    if target not in tags:
        raise typer.BadParameter(f"{target} is not a tag")
    sha = _git("rev-list", "-n", "1", target)
    result.data.update(env=env, to=target, commit=sha)
    result.add(
        f"Rollback {env} to {target} ({sha[:7]}). Steps (a person runs them; nothing here "
        "changes a service):"
    )
    for i, step in enumerate(rollback_steps(env, target, None), 1):
        result.add(f"{i}. {step}")
    result.finish()
