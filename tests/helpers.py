"""Helpers for the tests of tools/ and .claude/hooks/. Each test builds a temporary git repo."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_AUTHOR_NAME": "test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
}
ENV.pop("SPEC_BASE_BRANCH", None)


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], env=ENV, capture_output=True, text=True, check=True).stdout


def write(repo, path, text):
    p = Path(repo, path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def commit(repo, message="commit"):
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)


def init(repo):
    Path(repo).mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q", "-b", "main")
    commit(repo, "init")


def requirement(name, *scenarios):
    """Return the text of one requirement. Each scenario is 'ID title' or (heading, result)."""
    out = [f"### Requirement: {name}", f"The system SHALL do {name}.", ""]
    for s in scenarios:
        heading, result = s if isinstance(s, tuple) else (s, "ok")
        out += [f"#### Scenario: {heading}", "- **WHEN** the caller sends a request", f"- **THEN** the result is {result}", ""]
    return "\n".join(out)


def living(*requirements):
    return "# cap\n\n## Purpose\nTest capability.\n\n## Requirements\n" + "\n".join(requirements)


def delta(**sections):
    """delta(MODIFIED=[...], ADDED=[...]) returns the text of a delta spec."""
    return "\n".join(f"## {op} Requirements\n" + "\n".join(reqs) for op, reqs in sections.items())


def run_tool(name, cwd, *args):
    return subprocess.run([sys.executable, str(ROOT / "tools" / name), *args], cwd=cwd, env=ENV, capture_output=True, text=True)


def run_hook(name, project, tool_input, cwd=None, env=None):
    payload = json.dumps({"tool_input": tool_input, "cwd": str(cwd or project)})
    return subprocess.run(
        [sys.executable, str(ROOT / ".claude" / "hooks" / name)],
        input=payload, env={**ENV, "CLAUDE_PROJECT_DIR": str(project), **(env or {})}, capture_output=True, text=True,
    )


class RepoTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws = Path(self._tmp.name).resolve() / "ws"
        init(self.ws)
