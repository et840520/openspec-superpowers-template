#!/usr/bin/env python3
"""Make sure that each scenario of a change has a test. An added or modified scenario must have a test in the diff of this change.
Run in the workspace root before the merge, with each repo on the branch of the change:
tools/check_scenarios.py <change> [--base main] [--repos backend_code ...]
Without --repos, the list of sub-projects comes from repos.yaml."""
import argparse
import re
import subprocess
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("change")
ap.add_argument("--base", default="main")
ap.add_argument("--repos", nargs="*")
args = ap.parse_args()
if args.repos is None:
    listed = Path("repos.yaml")
    if not listed.exists():
        sys.exit("repos.yaml not found. Run in the workspace root, or give the sub-projects with --repos.")
    args.repos = [
        line.split(":", 1)[0].strip()
        for line in listed.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#") and ":" in line
    ]

SCN = re.compile(r"^#### Scenario:\s*([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-\d+)(?![\w-])")


def scenarios(path):
    """Return {ID: text}. Ignore the REMOVED section."""
    out, cur, removed = {}, None, False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            removed, cur = line.upper().startswith("## REMOVED"), None
        elif m := SCN.match(line):
            cur = None if removed else m.group(1)
            if cur:
                out[cur] = []
        elif line.startswith("#"):
            cur = None
        elif cur and line.strip():
            out[cur].append(line.strip())
    return {k: "\n".join(v) for k, v in out.items()}


def git(repo, *cmd):
    r = subprocess.run(["git", "-C", repo, *cmd], capture_output=True, text=True)
    return set(r.stdout.splitlines())


def test_files(repo, sub="."):
    """Return (all test files, test files in the diff)."""
    new = git(repo, "ls-files", "-o", "--exclude-standard", "--", sub)
    every = git(repo, "ls-files", "--", sub) | new
    changed = new | git(repo, "diff", "--name-only", "HEAD", "--", sub) \
        | git(repo, "diff", "--name-only", f"{args.base}...HEAD", "--", sub)
    is_test = lambda f: re.search(r"test|spec|e2e", f, re.I)
    return {f for f in every if is_test(f)}, {f for f in changed if is_test(f)}


def mentions(sid, repo, files):
    pat = re.compile(r"(?<![A-Za-z0-9])" + sid.replace("-", "[-_]") + r"(?!\d)", re.I)
    for f in files:
        p = Path(repo, f)
        if p.is_file() and pat.search(p.read_text(encoding="utf-8", errors="ignore")):
            return True
    return False


for repo in args.repos:
    if not Path(repo, ".git").exists():
        sys.exit(f"Sub-project {repo} not found. Run ./bootstrap.sh first.")
for repo in [".", *args.repos]:
    ok = subprocess.run(["git", "-C", repo, "rev-parse", "--verify", "-q", args.base], capture_output=True)
    if ok.returncode:
        sys.exit(f"{repo} has no base branch: {args.base}. Give it with --base.")

sources = [(".", *test_files(".", "e2e"))] + [(r, *test_files(r)) for r in args.repos]
deltas = sorted(Path("openspec/changes", args.change, "specs").glob("*/spec.md"))
if not deltas:
    sys.exit(f"No delta found for change: {args.change}")

failed = False
for delta in deltas:
    living_path = Path("openspec/specs", delta.parts[-2], "spec.md")
    living = scenarios(living_path) if living_path.exists() else {}
    for sid, body in scenarios(delta).items():
        is_new = living.get(sid) != body
        ok = any(mentions(sid, repo, changed if is_new else every) for repo, every, changed in sources)
        failed |= not ok
        kind = "added or modified" if is_new else "not modified"
        need = ", no test in the diff" if is_new else ", no test"
        print(f"{'OK     ' if ok else 'MISSING'} {sid} ({kind}{'' if ok else need})")
sys.exit(1 if failed else 0)
