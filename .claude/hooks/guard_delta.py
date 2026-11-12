#!/usr/bin/env python3
"""PreToolUse hook（Edit、Write）：禁止修改已確認的 delta。
已確認 = 檔案已經在 base branch 上。只有名稱以 -proposal 結尾的 branch 可以修改。
base branch 預設是 main，可用環境變數 SPEC_BASE_BRANCH 指定。"""
import json
import os
import re
import subprocess
import sys

data = json.load(sys.stdin)
root = os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or ".")
base = os.environ.get("SPEC_BASE_BRANCH", "main")
path = (data.get("tool_input") or {}).get("file_path") or ""
if not path:
    sys.exit(0)

rel = os.path.relpath(os.path.realpath(os.path.join(root, path)), root).replace(os.sep, "/")
if not re.match(r"openspec/changes/(?!archive/)[^/]+/specs/.+", rel):
    sys.exit(0)


def git(*cmd):
    return subprocess.run(["git", "-C", root, *cmd], capture_output=True, text=True)


branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
if branch.endswith("-proposal"):
    sys.exit(0)
if any(git("cat-file", "-e", f"{ref}:{rel}").returncode == 0 for ref in (base, f"origin/{base}")):
    print(
        f"已拒絕：{rel} 是已確認的 delta，目前的 branch 是 {branch}。\n"
        "停止實作，向使用者說明 delta 的問題。使用者同意後，"
        "在名稱以 -proposal 結尾的 branch 修改並開 PR。",
        file=sys.stderr,
    )
    sys.exit(2)
