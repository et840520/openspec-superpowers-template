#!/usr/bin/env python3
"""PreToolUse hook (Edit, Write): deny edits to an approved delta.
Approved = the file is on the base branch. Only a branch with a name that ends in -proposal can edit it.
The hook finds the repo and the branch of the file with git. Thus it also applies in a git worktree.
The base branch is main by default. Set the environment variable SPEC_BASE_BRANCH to change it."""
import json
import os
import re
import subprocess
import sys

data = json.load(sys.stdin)
project = os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or ".")
base = os.environ.get("SPEC_BASE_BRANCH", "main")
path = (data.get("tool_input") or {}).get("file_path") or ""
if not path:
    sys.exit(0)
path = os.path.realpath(os.path.join(data.get("cwd") or project, path))


def git(where, *cmd):
    return subprocess.run(["git", "-C", where, *cmd], capture_output=True, text=True)


def common_dir(where):
    """The shared .git directory. It is the same for a repo and all its worktrees."""
    out = git(where, "rev-parse", "--git-common-dir").stdout.strip()
    return os.path.realpath(os.path.join(where, out)) if out else ""


# The file can be new. Use the nearest directory that exists.
folder = os.path.dirname(path)
while folder and not os.path.isdir(folder):
    folder = os.path.dirname(folder)
top = git(folder, "rev-parse", "--show-toplevel").stdout.strip()
if not top or not common_dir(project) or common_dir(top) != common_dir(project):
    sys.exit(0)  # not a file of this repo

rel = os.path.relpath(path, os.path.realpath(top)).replace(os.sep, "/")
if not re.match(r"openspec/changes/(?!archive/)[^/]+/specs/.+", rel):
    sys.exit(0)

branch = git(top, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
if branch.endswith("-proposal"):
    sys.exit(0)
if any(git(top, "cat-file", "-e", f"{ref}:{rel}").returncode == 0 for ref in (base, f"origin/{base}")):
    print(
        f"Denied: {rel} is an approved delta, and the current branch is {branch}.\n"
        "Stop the implementation and tell the user about the problem in the delta. After the user agrees, "
        "edit the delta on a branch with a name that ends in -proposal and open a PR.",
        file=sys.stderr,
    )
    sys.exit(2)
