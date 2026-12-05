"""sg fix: the automated fix loop (SG-31 Part A, plan §15.3).

- `sg fix report --run <id>`: download the failed run's JUnit artifacts and failed log, write
  ops/reports/failures/<run>.md (+ .json) with failing tests, the PR's changed files and the
  likely related files.
- `sg fix run --run <id>`: CI attempt. Guardrail first (protected paths: report only). Then up
  to 3 Aider attempts on NVIDIA NIM's OpenAI-compatible endpoint with the `coding` model from
  ops/prompts/models.yaml; each attempt must stay under 200 changed lines, touch no protected
  path, pass `sg test affected` and break no previously passing test. The workflow pushes
  `autofix/<pr>-<run>` and opens a PR (never merged automatically) or an issue.
- `sg fix local --run <id>` (or plain `sg fix`): the same report, handed to Claude Code or Codex,
  whichever is installed, so fixes use the team's own subscriptions.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import typer
import yaml

from sg_cli import core, fixloop

app = typer.Typer(no_args_is_help=False, invoke_without_command=True)

FAILURES = Path("ops/reports/failures")
AUTOFIX = Path("ops/reports/autofix")
NIM_BASE = "https://integrate.api.nvidia.com/v1"


def _installed(name: str) -> bool:
    return shutil.which(name) is not None


def _gh(args: list[str], timeout: int = 300) -> tuple[int, str]:
    """gh with stdout only (warnings on stderr never break JSON) and a long timeout."""
    exe = core.which("gh")
    if exe is None:
        raise typer.BadParameter("the GitHub CLI (gh) is required")
    proc = subprocess.run(
        [exe, *args],
        cwd=core.repo_root(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=timeout,
    )
    return proc.returncode, proc.stdout


def _gh_json(args: list[str]) -> Any:
    code, out = _gh(args)
    if code != 0:
        raise typer.BadParameter(f"gh {' '.join(args[:3])} failed")
    return json.loads(out or "null")


def _latest_failed_run() -> str:
    _, branch = core.capture(["git", "rev-parse", "--abbrev-ref", "HEAD"])
    runs = _gh_json(
        [
            "run",
            "list",
            "--branch",
            branch.strip(),
            "--status",
            "failure",
            "--limit",
            "1",
            "--json",
            "databaseId",
        ]
    )
    if not runs:
        raise typer.BadParameter("no failed run on this branch; pass --run <id>")
    return str(runs[0]["databaseId"])


def build_report(run_id: str) -> fixloop.Report:
    root = core.repo_root()
    info = _gh_json(["run", "view", run_id, "--json", "headBranch,url,event,headSha,conclusion"])
    branch = info.get("headBranch") or "?"
    prs = _gh_json(["pr", "list", "--head", branch, "--state", "open", "--json", "number"])
    pr = int(prs[0]["number"]) if prs else None
    report = fixloop.Report(run_id=run_id, branch=branch, pr=pr, url=info.get("url", ""))

    failures: list[fixloop.Failure] = []
    with tempfile.TemporaryDirectory() as tmp:
        _gh(["run", "download", run_id, "-D", tmp], timeout=600)
        for xml in Path(tmp).rglob("*.xml"):
            got, _ = fixloop.parse_junit(xml.read_text(encoding="utf-8", errors="replace"))
            failures += got
    _, log = _gh(["run", "view", run_id, "--log-failed"])
    for f in fixloop.parse_log(core.redact_secrets(log)):
        if f.file and not (root / f.file).exists():
            f.file = fixloop.resolve_web_path(f.file)
        failures.append(f)
    for f in failures:
        f.message = core.redact_secrets(f.message)
    report.failures = _dedupe(failures)

    if pr:
        files = _gh_json(["pr", "view", str(pr), "--json", "files"])
        report.changed = sorted(f["path"] for f in files.get("files", []))
    related: set[str] = set()
    for f in report.failures:
        if f.file and fixloop.is_test_file(f.file) and (root / f.file).exists():
            text = (root / f.file).read_text(encoding="utf-8", errors="replace")
            related.update(fixloop.imports_of(f.file, text, root))
    report.related = sorted(related)
    return report


def _dedupe(failures: list[fixloop.Failure]) -> list[fixloop.Failure]:
    seen: set[str] = set()
    out = []
    for f in failures:
        if f.key() not in seen:
            seen.add(f.key())
            out.append(f)
    return out


def write_report(report: fixloop.Report) -> Path:
    folder = core.repo_root() / FAILURES
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{report.run_id}.md"
    path.write_text(report.markdown(), encoding="utf-8")
    side = {
        "run": report.run_id,
        "branch": report.branch,
        "pr": report.pr,
        "failures": len(report.failures),
        "blocked": report.blocked(),
        "edit_candidates": report.edit_candidates,
    }
    path.with_suffix(".json").write_text(json.dumps(side, indent=2), encoding="utf-8")
    return path


@app.callback()
def _default(ctx: typer.Context, run: str = typer.Option("", "--run")) -> None:
    """Plain `sg fix` is the local variant."""
    if ctx.invoked_subcommand is None:
        local(run=run)


@app.command("report", help="Write ops/reports/failures/<run>.md for a failed CI run.")
def report_cmd(
    run: str = typer.Option("", "--run", help="Actions run id (default: latest failed)"),
) -> None:
    result = core.Result("fix", "report")
    run = run or _latest_failed_run()
    rep = build_report(run)
    path = write_report(rep)
    result.data.update(run=run, report=str(path), failures=len(rep.failures), blocked=rep.blocked())
    result.add(f"wrote {path} ({len(rep.failures)} failures)")
    for r in rep.blocked():
        result.add(f"guardrail: {r}")
    result.finish()


def coding_model() -> str:
    cfg = yaml.safe_load(
        (core.repo_root() / "ops" / "prompts" / "models.yaml").read_text(encoding="utf-8")
    )
    models = cfg.get("models", cfg)
    return str(models["coding"])


def _junit_passed(folder: Path) -> tuple[set[str], list[fixloop.Failure]]:
    passed: set[str] = set()
    failed: list[fixloop.Failure] = []
    for xml in folder.glob("junit-*.xml"):
        f, p = fixloop.parse_junit(xml.read_text(encoding="utf-8", errors="replace"))
        passed |= p
        failed += f
    return passed, failed


def _affected(junit_dir: Path) -> tuple[bool, set[str], list[fixloop.Failure]]:
    code = core.run(["uv", "run", "sg", "test", "affected"], check=False)
    passed, failed = _junit_passed(junit_dir)
    return code == 0, passed, failed


def write_prompt(report_path: Path, extra: str = "") -> Path:
    """Guardrail rules, the previous rejection (if any) and the failure report."""
    prompt = report_path.with_suffix(".prompt.md")
    prompt.write_text(
        fixloop.instructions() + extra + "\n\n" + report_path.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    return prompt


def attempt_once(prompt: Path, files: list[str]) -> int:
    """One Aider run (flags checked against aider.chat/docs/config/options.html, Dec 2026)."""
    env = {
        "OPENAI_API_BASE": NIM_BASE,
        "OPENAI_API_KEY": os.environ.get("NIM_API_KEY", ""),
    }
    cmd = [
        "aider",
        "--model",
        f"openai/{coding_model()}",
        "--yes-always",
        "--no-auto-commits",
        "--no-dirty-commits",
        "--no-gitignore",
        "--no-analytics",
        "--no-check-update",
        "--no-show-model-warnings",
        "--no-show-release-notes",
        "--no-suggest-shell-commands",
        "--no-detect-urls",
        "--disable-playwright",
        "--message-file",
        str(prompt),
        *files,
    ]
    return core.run(cmd, env=env, check=False)


@app.command("run", help="CI attempt: guardrail, up to 3 Aider attempts, verification.")
def run_cmd(
    run: str = typer.Option(..., "--run", help="Actions run id of the failed CI run"),
    out: str = typer.Option("autofix-result.json", "--out"),
) -> None:
    result = core.Result("fix", "run")
    root = core.repo_root()
    rep = build_report(run)
    path = write_report(rep)
    outcome: dict[str, Any] = {"run": run, "branch": rep.branch, "pr": rep.pr, "report": str(path)}
    reasons = rep.blocked()
    if not os.environ.get("NIM_API_KEY"):
        reasons.append("NIM_API_KEY is not set: report only")
    if not _installed("aider"):
        reasons.append("aider is not installed: report only")
    attempts: list[dict[str, Any]] = []
    if not reasons:
        junit = root / "ops" / "reports" / "test"
        _, before_passed, _ = _affected(junit)
        extra = ""
        for i in range(1, fixloop.MAX_ATTEMPTS + 1):
            files = [f for f in rep.edit_candidates if (root / f).exists()][:12]
            attempt_once(write_prompt(path, extra), files)
            # New files count too: mark them intent-to-add (reports stay out).
            core.capture(["git", "add", "--intent-to-add", "-A", "--", ".", ":!ops/reports"])
            _, numstat = core.capture(["git", "diff", "--numstat"])
            problems = fixloop.verify_diff(numstat)
            if not problems:
                ok, _, after_failed = _affected(junit)
                broken = fixloop.regressions(before_passed, after_failed)
                if broken:
                    problems.append("previously passing tests now fail: " + ", ".join(broken[:5]))
                if not ok:
                    problems.append("sg test affected still fails")
            attempts.append({"attempt": i, "problems": problems})
            if not problems:
                outcome.update(status="fixed", attempts=attempts)
                break
            extra = "\nThe previous attempt was rejected: " + "; ".join(problems) + "\n"
            core.run(["git", "reset", "-q"], check=False)
            core.run(["git", "checkout", "--", "."], check=False)
            core.run(["git", "clean", "-fdq", "-e", "ops/reports"], check=False)
        else:
            reasons.append(f"no verified fix after {fixloop.MAX_ATTEMPTS} attempts")
    if outcome.get("status") != "fixed":
        outcome.update(status="report", reasons=reasons, attempts=attempts)
        outcome["autofix_report"] = str(write_autofix(rep, reasons, attempts))
    Path(out).write_text(json.dumps(outcome, indent=2), encoding="utf-8")
    result.data.update(outcome)
    result.add(f"autofix {outcome['status']} for run {run}")
    result.finish()


def write_autofix(rep: fixloop.Report, reasons: list[str], attempts: list[dict[str, Any]]) -> Path:
    folder = core.repo_root() / AUTOFIX
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{dt.date.today().isoformat()}-{rep.run_id}.md"
    first = rep.failures[0] if rep.failures else None
    hypothesis = (
        f"The first failure is `{first.key()}`; its error excerpt is in the failure report. "
        "Start from the files listed below."
        if first
        else "No located failure: the run likely failed in setup (install, build or a service)."
    )
    lines = [
        f"# Autofix: run {rep.run_id} (no code changes)",
        "",
        f"- Run: {rep.url}",
        f"- Branch: `{rep.branch}`" + (f" (PR #{rep.pr})" if rep.pr else ""),
        f"- Failure report: `{FAILURES.as_posix()}/{rep.run_id}.md`",
        "",
        "## Why the loop stopped",
        "",
        *[f"- {r}" for r in reasons],
        "",
        "## Root-cause hypothesis",
        "",
        hypothesis,
        "",
        "## Affected files",
        "",
        *([f"- `{p}`" for p in rep.edit_candidates] or ["- (none found)"]),
        "",
        "## Suggested fix",
        "",
        "Run `sg fix --run " + rep.run_id + "` locally: it opens Claude Code or Codex with this "
        "report and the protected-path rules. Changes in protected paths need a person (and an ADR "
        "for migrations, RLS, auth or legal text).",
    ]
    if attempts:
        lines += ["", "## Attempts", ""]
        lines += [f"- {a['attempt']}: {'; '.join(a['problems']) or 'ok'}" for a in attempts]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


@app.command("local", help="Build the report and open Claude Code or Codex with it.")
def local(run: str = typer.Option("", "--run")) -> None:
    result = core.Result("fix", "local")
    run = run or _latest_failed_run()
    rep = build_report(run)
    path = write_report(rep)
    prompt = fixloop.instructions() + "\n\n" + path.read_text(encoding="utf-8")
    tool = next((t for t in ("claude", "codex") if _installed(t)), None)
    result.data.update(run=run, report=str(path), tool=tool)
    if tool is None:
        result.add(f"wrote {path}; neither claude nor codex is installed, open it yourself")
        result.finish()
        return
    result.add(f"wrote {path}; opening {tool}")
    core.run([tool, prompt], check=False)
    result.finish()
