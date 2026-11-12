#!/usr/bin/env python3
"""PreToolUse hook (Edit, Write): deny edits to an approved delta.
Approved = the file is on the base branch. Only a branch with a name that ends in -proposal can edit it.
The base branch is main by default. Set the environment variable SPEC_BASE_BRANCH to change it."""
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
        f"Denied: {rel} is an approved delta, and the current branch is {branch}.\n"
        "Stop the implementation and tell the user about the problem in the delta. After the user agrees, "
        "edit the delta on a branch with a name that ends in -proposal and open a PR.",
        file=sys.stderr,
    )
    sys.exit(2)
