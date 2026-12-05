"""Automated fix loop (SG-31 Part A, plan §15.3): failure reports, guardrails and verification.

Pure functions here; `sg fix` (commands/fix.py) wires them to gh, git, Aider and the tests.
Reports carry test names, error excerpts and file paths only: CI logs never contain data rows
(fixtures are synthetic), and excerpts are passed through redact_secrets.
"""

from __future__ import annotations

import fnmatch
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

MAX_EXCERPT_LINES = 200
MAX_DIFF_LINES = 200
MAX_ATTEMPTS = 3
DAILY_CAP = 10

# Paths an automated fix may never touch (SG-31 step 3). Next 16 renamed middleware.ts to
# proxy.ts (SG-28), so both are listed.
PROTECTED: tuple[str, ...] = (
    "supabase/migrations/**",
    "supabase/tests/**",
    "apps/api/src/sg_api/deps.py",
    "apps/api/src/sg_api/core/**",
    "apps/web/src/middleware.ts",
    "apps/web/src/proxy.ts",
    ".github/**",
    "apps/web/src/content/legal/**",
    "docs/legal/**",
)
TEST_FILE: tuple[str, ...] = (
    "**/tests/**",
    "**/test_*.py",
    "**/*_test.py",
    "**/conftest.py",
    "**/*.test.ts",
    "**/*.test.tsx",
    "**/*.spec.ts",
    "**/*.spec.tsx",
    "**/e2e/**",
    "**/__tests__/**",
    "**/cassettes/**",
)


def _norm(path: str) -> str:
    p = path.replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    return p


def _match(path: str, patterns: Iterable[str]) -> bool:
    p = _norm(path)
    for pat in patterns:
        if fnmatch.fnmatchcase(p, pat):
            return True
        # "**/x" also matches "x" at the root
        if pat.startswith("**/") and fnmatch.fnmatchcase(p, pat[3:]):
            return True
    return False


def is_test_file(path: str) -> bool:
    return _match(path, TEST_FILE)


def is_protected(path: str) -> bool:
    """Protected area or any test file."""
    return _match(path, PROTECTED) or is_test_file(path)


# ---------------------------------------------------------------------------
# Failures from JUnit XML and CI logs
# ---------------------------------------------------------------------------


@dataclass
class Failure:
    test: str
    file: str | None
    message: str

    def key(self) -> str:
        return f"{self.file or '?'}::{self.test}"


def parse_junit(xml_text: str) -> tuple[list[Failure], set[str]]:
    """Failing tests (with excerpts) and the ids of passing tests from one JUnit file."""
    failures: list[Failure] = []
    passed: set[str] = set()
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return failures, passed
    for case in root.iter("testcase"):
        name = case.get("name", "?")
        cls = case.get("classname", "")
        file = case.get("file") or _file_from_classname(cls)
        bad = case.find("failure")
        if bad is None:
            bad = case.find("error")
        tid = f"{cls}::{name}"
        if bad is None:
            if case.find("skipped") is None:
                passed.add(tid)
            continue
        text = (bad.get("message") or "") + "\n" + (bad.text or "")
        failures.append(Failure(test=tid, file=file, message=text.strip()))
    return failures, passed


def _file_from_classname(cls: str) -> str | None:
    # pytest: "packages.ml.tests.test_x.TestY" -> packages/ml/tests/test_x.py
    parts = cls.split(".")
    for i in range(len(parts), 0, -1):
        if parts[i - 1].startswith("test_"):
            return "/".join(parts[:i]) + ".py"
    return None


LOG_PATTERNS: tuple[re.Pattern[str], ...] = (
    # tsc: src/a.ts(12,5): error TS2322: ...
    re.compile(
        r"(?P<file>[\w@./\-()\[\]]+\.(?:ts|tsx))\((?P<line>\d+),\d+\): error (?P<msg>TS\d+.*)"
    ),
    # tsc --pretty / biome / eslint: src/a.ts:12:5 - error TS2322
    re.compile(
        r"(?P<file>[\w@./\-()\[\]]+\.(?:ts|tsx|js|mjs)):(?P<line>\d+):\d+\s+-?\s*(?P<msg>.*error.*)"
    ),
    # mypy / ruff: pkg/a.py:12: error: ... | pkg/a.py:12:5: F401 ...
    re.compile(r"(?P<file>[\w./\-]+\.py):(?P<line>\d+):(?:\d+:)?\s*(?P<msg>(?:error|[A-Z]+\d+).*)"),
    # pytest short summary: FAILED path/test_x.py::test_y - AssertionError
    re.compile(r"FAILED (?P<file>[\w./\-]+\.py)::(?P<msg>\S+.*)"),
    # biome: path/file.ts:12:5 lint/style/x ━━━ | pnpm-lock.yaml format ━━━
    re.compile(
        r"(?P<file>[\w@./\-()\[\]]+\.\w+)(?::\d+:\d+)?\s+"
        r"(?P<msg>format|lint/\S+|assist/\S+|organizeImports)\s+━"
    ),
    # vitest: FAIL src/a.test.tsx > suite > test
    re.compile(r"FAIL\s+(?P<file>[\w@./\-()\[\]]+\.(?:ts|tsx))\s*(?P<msg>.*)"),
)
# GitHub log lines start with "<job>\t<step>\t<timestamp> "
_LOG_PREFIX = re.compile(r"^(?P<job>[^\t]*)\t[^\t]*\t\S+Z ")
_GH_ERROR = re.compile(r"##\[error\](?P<msg>.*)")
_GENERIC = "Process completed with exit code"


def parse_log(log: str, root: str = "") -> list[Failure]:
    """Errors from a failed CI log (`gh run view --log-failed`): located ones first, then
    step errors without a file."""
    out: list[Failure] = []
    seen: set[tuple[str, str]] = set()
    unlocated: list[Failure] = []
    for raw in log.splitlines():
        prefix = _LOG_PREFIX.match(raw)
        job = prefix.group("job") if prefix else ""
        line = _LOG_PREFIX.sub("", raw).strip()
        gh = _GH_ERROR.search(line)
        if gh and _GENERIC not in gh.group("msg"):
            name = f"{job}: {gh.group('msg')[:100]}"
            unlocated.append(Failure(test=name, file=None, message=line))
        for pat in LOG_PATTERNS:
            m = pat.search(line)
            if not m:
                continue
            file = _norm(m.group("file"))
            if root and file.startswith(root):
                file = file[len(root) :]
            msg = m.group("msg").strip()
            if (file, msg) not in seen:
                seen.add((file, msg))
                out.append(Failure(test=msg[:120], file=file, message=line))
            break
    known = {f.test for f in out}
    return out + [f for f in unlocated if f.test not in known]


def resolve_web_path(file: str) -> str:
    """tsc and vitest print paths relative to apps/web."""
    f = _norm(file)
    if f.startswith(("src/", "e2e/")):
        return "apps/web/" + f
    return f


# ---------------------------------------------------------------------------
# Related files
# ---------------------------------------------------------------------------

_PY_IMPORT = re.compile(r"^\s*(?:from\s+(sg_[\w.]+)\s+import|import\s+(sg_[\w.]+))", re.M)
_TS_IMPORT = re.compile(r"""(?:from|import)\s*\(?\s*["']([^"']+)["']""")
PY_SRC = {
    "sg_api": "apps/api/src/sg_api",
    "sg_ml": "packages/ml/src/sg_ml",
    "sg_sim": "packages/sim/src/sg_sim",
    "sg_data": "packages/data/src/sg_data",
    "sg_agents": "packages/agents/src/sg_agents",
    "sg_cli": "ops/scripts/src/sg_cli",
}


def imports_of(path: str, text: str, root: Path) -> list[str]:
    """Repo files a test imports (Python sg_* modules, TS relative and @/ imports)."""
    out: list[str] = []
    p = _norm(path)
    if p.endswith(".py"):
        for m in _PY_IMPORT.finditer(text):
            mod = m.group(1) or m.group(2)
            top, *rest = mod.split(".")
            base = PY_SRC.get(top)
            if not base:
                continue
            for cand in (f"{base}/{'/'.join(rest)}.py", f"{base}/{'/'.join(rest)}/__init__.py"):
                if rest and (root / cand).exists():
                    out.append(cand)
                    break
    elif p.endswith((".ts", ".tsx")):
        folder = Path(p).parent
        for m in _TS_IMPORT.finditer(text):
            spec = m.group(1)
            if spec.startswith("@/"):
                stem = Path("apps/web/src") / spec[2:]
            elif spec.startswith("."):
                stem = folder / spec
            else:
                continue
            for ext in (".ts", ".tsx", "/index.ts", "/index.tsx"):
                cand = _norm(str(stem) + ext)
                cand = _norm(str(Path(cand)))
                if (root / cand).exists():
                    out.append(cand)
                    break
    return sorted(set(out))


@dataclass
class Report:
    run_id: str
    branch: str
    pr: int | None
    url: str
    failures: list[Failure] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    related: list[str] = field(default_factory=list)

    @property
    def edit_candidates(self) -> list[str]:
        """Files a fix would most likely change: non-test files named in errors, the PR's
        changed source files, and source files the failing tests import."""
        named = {f.file for f in self.failures if f.file and not is_test_file(f.file)}
        pool = named | {c for c in self.changed if not is_test_file(c)} | set(self.related)
        return sorted(p for p in pool if p)

    def blocked(self) -> list[str]:
        """Reasons the loop must not attempt a fix (empty when it may)."""
        reasons: list[str] = []
        for f in self.failures:
            if f.file and _match(f.file, PROTECTED):
                reasons.append(f"failing check in a protected path: {f.file}")
        named = {f.file for f in self.failures if f.file}
        if named and all(is_test_file(n) for n in named) and not self.related:
            reasons.append("every failure points at a test file and no source file is related")
        for p in self.edit_candidates:
            if p in named and is_protected(p):
                reasons.append(f"the likely fix is in a protected path: {p}")
        if not any(f.file for f in self.failures):
            reasons.append("no failing test or located error found in the run")
        return sorted(set(reasons))

    def markdown(self) -> str:
        lines = [
            f"# CI failure report: run {self.run_id}",
            "",
            f"- Run: {self.url}",
            f"- Branch: `{self.branch}`" + (f" (PR #{self.pr})" if self.pr else ""),
            f"- Failures: {len(self.failures)}",
            "",
            "## Failing tests and errors",
            "",
        ]
        budget = MAX_EXCERPT_LINES
        for f in self.failures:
            excerpt = f.message.splitlines()[: min(20, max(budget, 0))]
            budget -= len(excerpt)
            lines += [f"### `{f.key()}`", "", "```text", *excerpt, "```", ""]
            if budget <= 0:
                lines += ["_(excerpts truncated at 200 lines)_", ""]
                break
        lines += ["## Files changed in the PR", ""]
        lines += [f"- `{c}`" for c in self.changed] or ["- (none known)"]
        lines += ["", "## Likely related files", ""]
        lines += [f"- `{c}`" for c in self.edit_candidates] or ["- (none found)"]
        lines += ["", "## Protected paths (never edited by the loop)", ""]
        lines += [f"- `{p}`" for p in PROTECTED] + ["- any test file"]
        reasons = self.blocked()
        if reasons:
            lines += ["", "## Guardrail", "", *[f"- {r}" for r in reasons]]
        return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Verification of an attempt
# ---------------------------------------------------------------------------


def diff_stats(numstat: str) -> tuple[int, list[str]]:
    """Total changed lines and files from `git diff --numstat`."""
    total, files = 0, []
    for line in numstat.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        added, deleted, path = parts
        total += (int(added) if added.isdigit() else 0) + (int(deleted) if deleted.isdigit() else 0)
        files.append(_norm(path))
    return total, files


def verify_diff(numstat: str) -> list[str]:
    total, files = diff_stats(numstat)
    problems: list[str] = []
    if not files:
        problems.append("the attempt changed nothing")
    if total > MAX_DIFF_LINES:
        problems.append(f"diff is {total} changed lines (max {MAX_DIFF_LINES})")
    problems += [f"touches a protected path: {f}" for f in files if is_protected(f)]
    return problems


def regressions(before_passed: set[str], after_failed: Sequence[Failure]) -> list[str]:
    """Tests that passed before the attempt and fail after it."""
    return sorted({f.test for f in after_failed} & before_passed)


PROMPT_RULES = """Fix the failing CI checks described in the report below with the smallest change.
Rules:
- Never edit these paths: {protected}, or any test file. If the fix needs one, stop and explain.
- Do not weaken RLS, auth, security headers, or test expectations.
- No patient data, employee names or secrets anywhere.
- Keep the diff under {max_lines} changed lines.
"""


def instructions() -> str:
    return PROMPT_RULES.format(protected=", ".join(PROTECTED), max_lines=MAX_DIFF_LINES)
