#!/usr/bin/env python3
"""確認 change 的每條 scenario 都有測試。新增或修改的 scenario 必須在這次的 diff 內有測試。
在 workspace 根目錄執行，各 repo 先 checkout 到 change 的 branch，合併前執行：
tools/check_scenarios.py <change> [--base main] [--repos backend_code ...]
沒有指定 --repos 時，讀取 repos.yaml 的子專案清單。"""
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
        sys.exit("找不到 repos.yaml。在 workspace 根目錄執行，或用 --repos 指定子專案。")
    args.repos = [
        line.split(":", 1)[0].strip()
        for line in listed.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#") and ":" in line
    ]

SCN = re.compile(r"^#### Scenario:\s*([A-Z]+-\d+)")


def scenarios(path):
    """回傳 {ID: 內文}。略過 REMOVED 區段。"""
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
    """回傳 (全部測試檔, diff 內的測試檔)。"""
    new = git(repo, "ls-files", "-o", "--exclude-standard", "--", sub)
    every = git(repo, "ls-files", "--", sub) | new
    changed = new | git(repo, "diff", "--name-only", "HEAD", "--", sub) \
        | git(repo, "diff", "--name-only", f"{args.base}...HEAD", "--", sub)
    is_test = lambda f: re.search(r"test|spec|e2e", f, re.I)
    return {f for f in every if is_test(f)}, {f for f in changed if is_test(f)}


def mentions(sid, repo, files):
    pat = re.compile(sid.replace("-", "[-_]"), re.I)
    for f in files:
        p = Path(repo, f)
        if p.is_file() and pat.search(p.read_text(encoding="utf-8", errors="ignore")):
            return True
    return False


for repo in args.repos:
    if not Path(repo, ".git").exists():
        sys.exit(f"找不到子專案 {repo}。先執行 ./bootstrap.sh。")
for repo in [".", *args.repos]:
    ok = subprocess.run(["git", "-C", repo, "rev-parse", "--verify", "-q", args.base], capture_output=True)
    if ok.returncode:
        sys.exit(f"{repo} 沒有 base branch: {args.base}。用 --base 指定。")

sources = [(".", *test_files(".", "e2e"))] + [(r, *test_files(r)) for r in args.repos]
deltas = sorted(Path("openspec/changes", args.change, "specs").glob("*/spec.md"))
if not deltas:
    sys.exit(f"找不到 change 的 delta: {args.change}")

failed = False
for delta in deltas:
    living_path = Path("openspec/specs", delta.parts[-2], "spec.md")
    living = scenarios(living_path) if living_path.exists() else {}
    for sid, body in scenarios(delta).items():
        is_new = living.get(sid) != body
        ok = any(mentions(sid, repo, changed if is_new else every) for repo, every, changed in sources)
        failed |= not ok
        kind = "新增或修改" if is_new else "未修改"
        need = "，diff 內沒有測試" if is_new else "，沒有測試"
        print(f"{'OK     ' if ok else 'MISSING'} {sid} ({kind}{'' if ok else need})")
sys.exit(1 if failed else 0)
