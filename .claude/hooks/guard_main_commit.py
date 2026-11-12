#!/usr/bin/env python3
"""PreToolUse hook（Bash）：禁止在 spec repo 的 base branch 上 commit 或 merge。
子專案不受影響。base branch 預設是 main，可用環境變數 SPEC_BASE_BRANCH 指定。"""
import json
import os
import re
import subprocess
import sys

data = json.load(sys.stdin)
root = os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or ".")
base = os.environ.get("SPEC_BASE_BRANCH", "main")
cmd = (data.get("tool_input") or {}).get("command") or ""

if not re.search(r"\bgit\b[^|;&]*\b(commit|merge)\b", cmd):
    sys.exit(0)
# 同一個指令先切換 branch 再 commit：無法預知結果，放行。
if re.search(r"\bgit\b[^|;&]*\b(checkout|switch)\b", cmd):
    sys.exit(0)

# 找出 git 指令作用的目錄：git -C <dir>，或開頭的 cd <dir> &&
ARG = r"(\"[^\"]+\"|'[^']+'|[^\s;&]+)"
m = re.search(r"\bgit\s+-C\s+" + ARG, cmd) or re.match(r"\s*cd\s+" + ARG + r"\s*(?:&&|;)", cmd)
cwd = data.get("cwd") or root
where = os.path.join(cwd, m.group(1).strip("\"'")) if m else cwd


def git(*args):
    return subprocess.run(["git", "-C", where, *args], capture_output=True, text=True).stdout.strip()


top = git("rev-parse", "--show-toplevel")
if not top or os.path.realpath(top) != root:
    sys.exit(0)
if git("rev-parse", "--abbrev-ref", "HEAD") == base:
    print(
        f"已拒絕：不得在 spec repo 的 {base} 上 commit 或 merge。\n"
        "先建立 branch（proposal 用 <change>-proposal，最後一個 PR 用 <change>），再 commit 並開 PR。",
        file=sys.stderr,
    )
    sys.exit(2)
