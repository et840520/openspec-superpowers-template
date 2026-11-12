#!/usr/bin/env python3
"""檢查進行中的 change。在 spec repo 根目錄執行：tools/check_overlap.py [--warn overlap stale]
重疊：兩個 change 修改同一條 requirement。
ID 重複：新增的 scenario ID 已經被使用。
過期：delta commit 之後，living spec 的同一條 requirement 已經改變。
--warn 後面列出的類別（overlap、duplicate、stale）只顯示，不算失敗。CI 用 --warn overlap stale。"""
import argparse
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--warn", nargs="*", default=[], choices=["overlap", "duplicate", "stale"])
args = ap.parse_args()

ROOT = Path("openspec")
SECTION = re.compile(r"^## (ADDED|MODIFIED|REMOVED|RENAMED) Requirements", re.I)
REQ = re.compile(r"Requirement:\s*(.+?)`?\s*$")
SCN = re.compile(r"^#### Scenario:\s*([A-Z]+-\d+)")


def git(*cmd):
    return subprocess.run(["git", *cmd], capture_output=True, text=True).stdout


def block(spec_text, req):
    """回傳 living spec 內一條 requirement 的內文。"""
    out, inside = [], False
    for line in spec_text.splitlines():
        if line.startswith("### "):
            m = REQ.search(line)
            inside = bool(m and m.group(1).strip() == req)
        elif line.startswith("## "):
            inside = False
        elif inside and line.strip():
            out.append(line.strip())
    return "\n".join(out)


touched = defaultdict(set)  # (capability, requirement) -> change 名稱
ids = defaultdict(set)      # scenario ID -> 來源
errors = []

for spec in ROOT.glob("specs/*/spec.md"):
    for line in spec.read_text(encoding="utf-8").splitlines():
        if m := SCN.match(line):
            ids[m.group(1)].add(f"living spec ({spec.parts[2]})")

for delta in sorted(ROOT.glob("changes/*/specs/*/spec.md")):
    change, cap = delta.parts[2], delta.parts[4]
    living = ROOT / "specs" / cap / "spec.md"
    base = git("log", "-1", "--format=%H", "--", str(delta)).strip()
    old = git("show", f"{base}:{living.as_posix()}") if base else ""
    new = living.read_text(encoding="utf-8") if living.exists() else ""
    op = None
    for line in delta.read_text(encoding="utf-8").splitlines():
        if m := SECTION.match(line):
            op = m.group(1).upper()
        elif op == "ADDED" and (m := SCN.match(line)):
            ids[m.group(1)].add(change)
        elif op and (line.startswith("### ") or op == "RENAMED") and (m := REQ.search(line)):
            req = m.group(1).strip()
            touched[(cap, req)].add(change)
            is_target = op != "ADDED" and "TO:" not in line
            if base and is_target and block(old, req) != block(new, req):
                errors.append(("stale", f"過期 {change}: {cap} / {req} 在 delta commit 之後已改變"))

for (cap, req), changes in sorted(touched.items()):
    if len(changes) > 1:
        errors.append(("overlap", f"重疊 {cap} / {req}: {', '.join(sorted(changes))}"))
for sid, sources in sorted(ids.items()):
    if len(sources) > 1:
        errors.append(("duplicate", f"ID 重複 {sid}: {', '.join(sorted(sources))}"))

for kind, msg in errors:
    print(("警告 " if kind in args.warn else "錯誤 ") + msg)
if not errors:
    print("OK 沒有重疊、重複或過期")
sys.exit(1 if any(kind not in args.warn for kind, _ in errors) else 0)
