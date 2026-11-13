#!/usr/bin/env python3
"""PreToolUse hook (Bash): deny commit and merge on the base branch of the spec repo.
Sub-projects are not affected.
The hook also denies a force push. This applies to each repo.
The hook finds the repo and the branch of the command with git. Thus it also applies in a git worktree.
The base branch is main by default. Set the environment variable SPEC_BASE_BRANCH to change it."""
import json
import os
import re
import subprocess
import sys

data = json.load(sys.stdin)
project = os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or ".")
base = os.environ.get("SPEC_BASE_BRANCH", "main")
cmd = (data.get("tool_input") or {}).get("command") or ""

ARG = r"(\"[^\"]+\"|'[^']+'|[^\s;&]+)"
# commit or merge must be the git subcommand: git [-C <dir>] [-c <k=v>] [--option] commit
OPTS = r"(?:\s+(?:-[Cc]\s+" + ARG + r"|--?[\w-]+(?:=\S+)?))*"
# A force push: git push with --force, --force-with-lease, -f, or a refspec that starts with +
if re.search(r"\bgit" + OPTS + r"\s+push\b[^|;&]*\s(--force[\w-]*|-[a-zA-Z]*f[a-zA-Z]*|\+[\w./-]+)(?=\s|$|[;&|])", cmd):
    print(
        "Denied: do not use a force push.\n"
        "Add commits to the branch. To update an archive: revert the archive commit, merge the base branch, and do the archive again.",
        file=sys.stderr,
    )
    sys.exit(2)
if not re.search(r"\bgit" + OPTS + r"\s+(commit|merge)\b", cmd):
    sys.exit(0)
# The same command changes the branch before the commit: the result is not known, thus allow it.
if re.search(r"\bgit\b[^|;&]*\b(checkout|switch)\b", cmd):
    sys.exit(0)

# Find the directory that the git command uses: git -C <dir>, or cd <dir> && at the start
m = re.search(r"\bgit\s+-C\s+" + ARG, cmd) or re.match(r"\s*cd\s+" + ARG + r"\s*(?:&&|;)", cmd)
cwd = data.get("cwd") or project
where = os.path.join(cwd, m.group(1).strip("\"'")) if m else cwd


def git(folder, *args):
    return subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True).stdout.strip()


def common_dir(folder):
    """The shared .git directory. It is the same for a repo and all its worktrees."""
    out = git(folder, "rev-parse", "--git-common-dir")
    return os.path.realpath(os.path.join(folder, out)) if out else ""


if not common_dir(project) or common_dir(where) != common_dir(project):
    sys.exit(0)  # a different repo
if git(where, "rev-parse", "--abbrev-ref", "HEAD") == base:
    print(
        f"Denied: do not commit or merge on {base} of the spec repo.\n"
        "Create a branch first (<change>-proposal for a proposal, <change> for the last PR). Then commit and open a PR.",
        file=sys.stderr,
    )
    sys.exit(2)
