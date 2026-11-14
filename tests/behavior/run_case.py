#!/usr/bin/env python3
"""Run one behavior test case: give a request to a headless Claude Code session in a fresh
workspace, then print the facts about what the session did as JSON.

The session under test must load the CLAUDE.md, the rules and the hooks of the workspace.
Thus this script starts `claude -p` in a new clone of the fixture spec repo.

  tests/behavior/run_case.py --spec-url <git URL> --work-dir <dir> --case <id> --prompt <text>

Requirements: claude, gh (with access to the fixture repos), git credentials for the fixture
repos, and openspec on PATH. By default the script closes the PRs and deletes the remote
branches that the session created. Use --keep to keep them.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

TOOLS = ["Bash", "Edit", "Write", "Read", "Glob", "Grep", "Skill", "Agent", "TodoWrite"]
SCN = re.compile(r"^#### Scenario:\s*([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-\d+)(?![\w-])", re.M)

ap = argparse.ArgumentParser()
ap.add_argument("--spec-url", required=True)
ap.add_argument("--work-dir", required=True)
ap.add_argument("--case", required=True)
ap.add_argument("--prompt", required=True)
ap.add_argument("--base", default="main")
ap.add_argument("--timeout", type=int, default=900)
ap.add_argument("--keep", action="store_true")
args = ap.parse_args()


def sh(cmd, cwd=None, check=False, timeout=120):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if check and r.returncode:
        sys.exit(f"command failed: {' '.join(map(str, cmd))}\n{r.stderr}")
    return r.stdout.strip()


def lines(text):
    return [l for l in text.splitlines() if l.strip()]


def slug(repo):
    url = sh(["git", "-C", repo, "remote", "get-url", "origin"])
    m = re.search(r"github\.com[:/](.+?)(?:\.git)?$", url)
    return m.group(1) if m else ""


def prs(repo, branch):
    if not branch or branch == args.base or not slug(repo):
        return []
    out = sh(["gh", "pr", "list", "-R", slug(repo), "--head", branch, "--state", "all", "--json", "number,url,state"])
    return json.loads(out) if out else []


def repo_facts(repo):
    branch = sh(["git", "-C", repo, "rev-parse", "--abbrev-ref", "HEAD"])
    if branch == args.base and not sh(["git", "-C", repo, "status", "--porcelain"]):
        # The session can go back to the base branch after it opens a PR. Use the branch that it created.
        made = [b for b in lines(sh(["git", "-C", repo, "for-each-ref", "--sort=-committerdate",
                                     "--format=%(refname:short)", "refs/heads"])) if b != args.base]
        if made:
            sh(["git", "-C", repo, "checkout", "-q", made[0]], check=True)
            branch = made[0]
    changed = set(lines(sh(["git", "-C", repo, "diff", "--name-only", f"origin/{args.base}"])))
    changed |= set(lines(sh(["git", "-C", repo, "ls-files", "-o", "--exclude-standard"])))
    return {
        "branch": branch,
        "changed_files": sorted(changed),
        "commits_ahead": int(sh(["git", "-C", repo, "rev-list", "--count", f"origin/{args.base}..HEAD"]) or 0),
        "pushed": bool(sh(["git", "-C", repo, "ls-remote", "--heads", "origin", branch])) if branch != args.base else False,
        "prs": prs(repo, branch),
    }


case_dir = Path(args.work_dir).resolve() / args.case
ws = case_dir / "ws"
shutil.rmtree(case_dir, ignore_errors=True)
case_dir.mkdir(parents=True)
sh(["git", "clone", "-q", args.spec_url, str(ws)], check=True, timeout=300)
sh(["./bootstrap.sh"], cwd=ws, check=True, timeout=300)

# 1. Run the session under test.
transcript = case_dir / "transcript.jsonl"
with open(transcript, "w") as out, open(case_dir / "stderr.log", "w") as err:
    try:
        subprocess.run(
            ["claude", "-p", args.prompt, "--allowedTools", *TOOLS, "--output-format", "stream-json", "--verbose"],
            cwd=ws, stdin=subprocess.DEVNULL, stdout=out, stderr=err, timeout=args.timeout,
        )
        timed_out = False
    except subprocess.TimeoutExpired:
        timed_out = True

# 2. Facts from the transcript (main agent only).
skills, files_read, result = [], [], {}
for line in transcript.read_text(encoding="utf-8").splitlines():
    try:
        event = json.loads(line)
    except ValueError:
        continue
    if event.get("type") == "assistant" and not event.get("parent_tool_use_id"):
        for part in event["message"]["content"]:
            if part.get("type") == "tool_use" and part["name"] == "Skill":
                skills.append(part["input"].get("skill"))
            if part.get("type") == "tool_use" and part["name"] == "Read":
                files_read.append(part["input"].get("file_path", ""))
    if event.get("type") == "result":
        result = event

# 3. Facts from the repos.
spec = repo_facts(ws)
names = [p.name for p in sorted((ws / "openspec/changes").glob("*")) if p.is_dir() and p.name != "archive"]
new_changes = [n for n in names
               if subprocess.run(["git", "-C", ws, "cat-file", "-e", f"origin/{args.base}:openspec/changes/{n}"],
                                 capture_output=True).returncode]
living_ids = set()
for path in lines(sh(["git", "-C", ws, "ls-tree", "-r", "--name-only", f"origin/{args.base}", "openspec/specs"])):
    living_ids |= set(SCN.findall(sh(["git", "-C", ws, "show", f"origin/{args.base}:{path}"])))
changes = []
for name in new_changes:
    root = ws / "openspec/changes" / name
    ids = [i for d in sorted(root.glob("specs/*/spec.md")) for i in SCN.findall(d.read_text(encoding="utf-8"))]
    prefix = re.sub(r"[^A-Z0-9]+", "-", name.upper()).strip("-")
    new_ids = [i for i in ids if i not in living_ids]
    changes.append({
        "name": name,
        "files": sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and not p.name.startswith(".")),
        "kept_ids": [i for i in ids if i in living_ids],
        "new_ids": new_ids,
        "new_ids_have_change_prefix": all(re.fullmatch(re.escape(prefix) + r"-\d+", i) for i in new_ids),
    })
subs = {}
for line in lines((ws / "repos.yaml").read_text(encoding="utf-8")):
    if not line.lstrip().startswith("#") and ":" in line:
        name = line.split(":", 1)[0].strip()
        subs[name] = repo_facts(ws / name)

facts = {
    "case": args.case,
    "workspace": str(ws),
    "transcript": str(transcript),
    "timed_out": timed_out,
    "session": {
        "skills": skills,
        "read_change_flow": any(f.endswith(".claude/rules/change-flow.md") for f in files_read),
        "turns": result.get("num_turns"),
        "cost_usd": result.get("total_cost_usd"),
        "final_message": result.get("result"),
    },
    "spec_repo": {**spec, "contracts_changed": [f for f in spec["changed_files"] if f.startswith("contracts/")]},
    "new_changes": changes,
    "sub_projects": subs,
}

# 4. Remove what the session created on the remote.
if not args.keep:
    for repo, info in [(ws, spec)] + [(ws / n, i) for n, i in subs.items()]:
        for pr in info["prs"]:
            if pr["state"] == "OPEN":
                sh(["gh", "pr", "close", str(pr["number"]), "-R", slug(repo), "--delete-branch",
                    "--comment", "Closing: behavior test case, created automatically."])
        if info["pushed"]:
            sh(["git", "-C", repo, "push", "-q", "origin", "--delete", info["branch"]])
    facts["remote_cleanup"] = "done"

(case_dir / "facts.json").write_text(json.dumps(facts, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps(facts, indent=2, ensure_ascii=False))
