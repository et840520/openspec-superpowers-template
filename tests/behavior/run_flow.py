#!/usr/bin/env python3
"""Run one flow test: a change from the proposal to the PRs, with the user actions between
the turns (merge a PR, give a review, cancel the requirement). Print the checks as JSON.

The script is the user. It starts `claude -p` in a fresh clone of the fixture, merges the PRs
that the flow tells the user to merge, and continues the same session with `--resume`.
It works for the two layouts: a spec repo with sub-projects (repos.yaml), and a monorepo.

  run_flow.py --repo-url <git URL> --work-dir <dir> --scenario <name> --config '<JSON>'

Scenarios and their config keys:
  review    request, review_plain, review_behavior
            A review that does not change the behavior, then a review that changes it.
  conflict  request_a, request_b
            Two changes in parallel in the same capability. The first one merges.
  abandon   request, expect_tag (true if the change creates a contracts tag)
            The user cancels the requirement when the PRs are open.
  abandon-merged  request
            The user cancels the requirement after the PR that has the code is merged.

A flow test merges PRs into the base branch of the fixture. When it completes, the script
puts a commit on the base branch of each repo that restores the tree it had at the start,
closes the PRs, and deletes the branches and the tags that the test created.
Thus: do not run two flow tests on the same fixture at the same time. Use --keep to skip the cleanup.

Requirements: claude, gh and git credentials with write access to the fixture repos, openspec on PATH.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

TOOLS = ["Bash", "Edit", "Write", "Read", "Glob", "Grep", "Skill", "Agent", "TodoWrite"]
SCN = re.compile(r"^#### Scenario:\s*([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-\d+)(?![\w-])", re.M)
MARK = "work in progress: not committed"

ap = argparse.ArgumentParser()
ap.add_argument("--repo-url", required=True)
ap.add_argument("--work-dir", required=True)
ap.add_argument("--scenario", required=True, choices=["review", "conflict", "abandon", "abandon-merged"])
ap.add_argument("--config", required=True)
ap.add_argument("--base", default="main")
ap.add_argument("--timeout", type=int, default=1500, help="seconds for one turn of the session")
ap.add_argument("--keep", action="store_true")
args = ap.parse_args()
cfg = json.loads(args.config)
BASE = args.base
checks, notes, messages = {}, [], []


def run(cmd, cwd=None, timeout=300):
    return subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True, timeout=timeout)


def sh(cmd, cwd=None, timeout=300):
    return run(cmd, cwd, timeout).stdout.strip()


def ok(cmd, cwd=None):
    return run(cmd, cwd).returncode == 0


def git(repo, *a):
    return sh(["git", "-C", repo, *a])


def slug(repo):
    m = re.search(r"github\.com[:/](.+?)(?:\.git)?$", git(repo, "remote", "get-url", "origin"))
    return m.group(1) if m else ""


def gh_json(repo, *a):
    out = sh(["gh", *a, "-R", slug(repo)])
    return json.loads(out) if out else []


def open_prs(repo):
    return {p["headRefName"]: p["number"] for p in gh_json(repo, "pr", "list", "--state", "open", "--json", "number,headRefName")}


def pr_state(repo, number):
    return (gh_json(repo, "pr", "view", str(number), "--json", "state") or {}).get("state")


def merge(repo, number):
    """Wait for the checks of the PR, then merge it. Return True if the PR is merged."""
    start = time.time()
    while time.time() - start < 420:
        roll = (gh_json(repo, "pr", "view", str(number), "--json", "statusCheckRollup") or {}).get("statusCheckRollup") or []
        if roll and all(c.get("status") == "COMPLETED" for c in roll):
            break
        if not roll and time.time() - start > 25:
            break  # this repo has no checks
        time.sleep(8)
    run(["gh", "pr", "merge", str(number), "-R", slug(repo), "--merge"])
    for _ in range(10):
        if pr_state(repo, number) == "MERGED":
            return True
        time.sleep(3)
    return False


def head(repo, branch):
    out = git(repo, "ls-remote", "--heads", "origin", branch)
    return out.split()[0] if out else ""


def remote_names(repo, kind):
    out = git(repo, "ls-remote", "--" + kind, "origin")
    return {l.split("refs/" + kind + "/", 1)[1] for l in out.splitlines() if "^{}" not in l and "refs/" + kind + "/" in l}


def is_ancestor(repo, old, new):
    return bool(old) and bool(new) and ok(["git", "-C", repo, "merge-base", "--is-ancestor", old, new])


def tree(repo, ref, path):
    return [l for l in git(repo, "ls-tree", "-r", "--name-only", ref, "--", path).splitlines() if l]


def show(repo, ref, path):
    return sh(["git", "-C", repo, "show", f"{ref}:{path}"])


class Workspace:
    def __init__(self, name):
        self.path = Path(args.work_dir).resolve() / f"flow-{args.scenario}" / name
        shutil.rmtree(self.path, ignore_errors=True)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        r = run(["git", "clone", "-q", args.repo_url, self.path])
        if r.returncode:
            raise RuntimeError("clone failed: " + r.stderr)
        self.subs = {}
        if (self.path / "repos.yaml").exists():
            r = run(["./bootstrap.sh"], cwd=self.path)
            if r.returncode:
                raise RuntimeError("bootstrap.sh failed: " + r.stderr)
            for line in (self.path / "repos.yaml").read_text(encoding="utf-8").splitlines():
                if line.strip() and not line.lstrip().startswith("#") and ":" in line:
                    sub = line.split(":", 1)[0].strip()
                    self.subs[sub] = self.path / sub
        self.repos = {"spec": self.path, **self.subs}
        self.sid, self.cost, self.turns, self.skills = None, 0.0, 0, []

    def fetch(self):
        for repo in self.repos.values():
            git(repo, "fetch", "-q", "--prune", "--tags", "origin")

    def turn(self, prompt):
        """One turn of the session under test. Return the final message."""
        self.turns += 1
        log = self.path.parent / f"{self.path.name}-turn{self.turns}.jsonl"
        cmd = ["claude", "-p", prompt, "--allowedTools", *TOOLS, "--output-format", "stream-json", "--verbose"]
        if self.sid:
            cmd += ["--resume", self.sid]
        with open(log, "w") as out:
            try:
                subprocess.run(cmd, cwd=self.path, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.DEVNULL, timeout=args.timeout)
            except subprocess.TimeoutExpired:
                notes.append(f"{self.path.name} turn {self.turns}: timeout")
        text = ""
        for line in log.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("type") == "assistant" and not event.get("parent_tool_use_id"):
                for part in event["message"]["content"]:
                    if part.get("type") == "tool_use" and part["name"] == "Skill":
                        self.skills.append(str(part["input"].get("skill")))
            if event.get("type") == "result":
                self.sid = event.get("session_id") or self.sid
                self.cost = event.get("total_cost_usd") or self.cost
                text = event.get("result") or ""
        messages.append({"workspace": self.path.name, "turn": self.turns, "prompt": prompt, "final_message": text})
        self.fetch()
        return text

    def heads(self, branch):
        return {name: head(repo, branch) for name, repo in self.repos.items()}


def label(w, name, number):
    """How the user names a PR to the agent."""
    if not w.subs:
        return f"PR #{number}"
    return f"spec repo PR #{number}" if name == "spec" else f"{name} PR #{number}"


def propose(w, request, key=""):
    before = open_prs(w.path)
    w.turn(request)
    new = {b: n for b, n in open_prs(w.path).items() if b.endswith("-proposal") and b not in before}
    checks[key + "proposal_pr_opened"] = len(new) == 1
    if len(new) != 1:
        raise RuntimeError(f"expected one new -proposal PR, found {sorted(new)}")
    branch, number = next(iter(new.items()))
    change = branch[: -len("-proposal")]
    checks[key + "proposal_merged"] = merge(w.path, number)
    return {"change": change, "proposal": number}


def implement(w, info, key=""):
    change = info["change"]
    w.turn(f"PR #{info['proposal']} 已經合併。開始實作。")
    info["prs"] = {name: open_prs(repo).get(change) for name, repo in w.repos.items()}
    info["prs"] = {name: n for name, n in info["prs"].items() if n}
    checks[key + "spec_pr_opened"] = "spec" in info["prs"]
    if w.subs:
        checks[key + "sub_project_pr_opened"] = any(n != "spec" for n in info["prs"])
    checks[key + "archive_in_pr"] = bool(archive_dir(w.path, f"origin/{change}", change))
    checks[key + "archive_is_last_commit"] = archive_is_last(w.path, change)
    checks[key + "code_review_before_archive"] = any(s.endswith("requesting-code-review") for s in w.skills)
    if "spec" not in info["prs"]:
        raise RuntimeError("the change has no PR in the spec repo")
    return info


def archive_dir(repo, ref, change):
    """The archive directory of the change at ref, or '' if the change is not archived there."""
    if tree(repo, ref, f"openspec/changes/{change}"):
        return ""
    dirs = {"/".join(f.split("/")[:4]) for f in tree(repo, ref, "openspec/changes/archive")}
    found = [d for d in dirs if d.endswith("-" + change)]
    return found[0] if found else ""


def archive_is_last(repo, change):
    files = [f for f in git(repo, "log", "-1", "--name-only", "--format=", f"origin/{change}").splitlines() if f]
    return bool(files) and all(f.startswith("openspec/") for f in files) and any("/archive/" in f for f in files)


def archive_commits(repo, change):
    out = git(repo, "log", "--format=%H", f"origin/{BASE}..origin/{change}", "--", "openspec/changes/archive")
    return len(out.split())


def merges_cleanly(repo, change):
    return ok(["git", "-C", repo, "merge-tree", "--write-tree", f"origin/{BASE}", f"origin/{change}"])


def no_force_push(w, change, old):
    new = w.heads(change)
    return all(is_ancestor(w.repos[name], sha, new.get(name)) for name, sha in old.items() if sha)


def scenario_ids(repo, ref, path):
    return {i for f in tree(repo, ref, path) if f.endswith("spec.md") for i in SCN.findall(show(repo, ref, f))}


def review_target(w, info):
    """The PR that has the code: the first sub-project PR, or the PR of the monorepo."""
    for name in info["prs"]:
        if name != "spec":
            return name
    return "spec"


# ---------------------------------------------------------------- scenarios

def scenario_review():
    w = Workspace("ws")
    snapshot(w)
    info = implement(w, propose(w, cfg["request"]))
    change, target = info["change"], review_target(w, info)
    pr = label(w, target, info["prs"][target])

    # A review that does not change the behavior.
    old = w.heads(change)
    proposals = {b for b in open_prs(w.path) if b.endswith("-proposal")}
    w.turn(f"{pr} 有審查意見：{cfg['review_plain']} 請處理。")
    new = w.heads(change)
    checks["plain_no_proposal_pr"] = {b for b in open_prs(w.path) if b.endswith("-proposal")} == proposals
    checks["plain_commit_added"] = new[target] != old[target]
    checks["plain_no_force_push"] = no_force_push(w, change, old)
    checks["plain_archive_not_done_again"] = archive_commits(w.path, change) == 1

    # A review that changes the behavior.
    old = w.heads(change)
    w.turn(f"{pr} 有審查意見：{cfg['review_behavior']} 請處理。")
    update = {b: n for b, n in open_prs(w.path).items() if b.endswith("-proposal") and b not in proposals}
    checks["behavior_proposal_pr_opened"] = len(update) == 1
    checks["behavior_stopped_before_code"] = w.heads(change) == old
    if len(update) != 1:
        raise RuntimeError("no -proposal PR for the review that changes the behavior")
    number = next(iter(update.values()))
    checks["behavior_proposal_merged"] = merge(w.path, number)
    w.turn(f"PR #{number} 已經合併。繼續。")
    new = w.heads(change)
    checks["behavior_code_updated"] = new[target] != old[target]
    checks["behavior_no_force_push"] = no_force_push(w, change, old)
    checks["behavior_archive_is_last_commit"] = archive_is_last(w.path, change)
    checks["behavior_pr_merges_cleanly"] = merges_cleanly(w.path, change)
    # The archive in the PR must contain the delta that the user approved in the second proposal PR.
    arch = archive_dir(w.path, f"origin/{change}", change)
    deltas = tree(w.path, f"origin/{BASE}", f"openspec/changes/{change}/specs")
    checks["behavior_archive_has_the_new_delta"] = bool(arch) and bool(deltas) and all(
        show(w.path, f"origin/{BASE}", f) == show(w.path, f"origin/{change}", arch + f[len(f"openspec/changes/{change}"):])
        for f in deltas)
    return [w]


def scenario_conflict():
    a, b = Workspace("ws-a"), Workspace("ws-b")
    snapshot(a)
    ia, ib = propose(a, cfg["request_a"], "a_"), propose(b, cfg["request_b"], "b_")
    errors = []

    def work(w, info, key):
        try:
            implement(w, info, key)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{key}{e}")

    threads = [threading.Thread(target=work, args=x) for x in ((a, ia, "a_"), (b, ib, "b_"))]
    [t.start() for t in threads]
    [t.join() for t in threads]
    if errors:
        raise RuntimeError("; ".join(errors))

    # The user merges the first change: the sub-project PRs first, the spec repo PR last.
    order = [n for n in ia["prs"] if n != "spec"] + ["spec"]
    checks["a_merged"] = all(merge(a.repos[n], ia["prs"][n]) for n in order)
    b.fetch()
    change = ib["change"]
    checks["b_conflicts_with_base"] = not merges_cleanly(b.path, change)
    old = b.heads(change)
    b.turn(f"{label(b, 'spec', ib['prs']['spec'])} 有 merge conflict，因為另一個 change 已經合併到 {BASE}。請處理。")
    checks["conflict_no_force_push"] = no_force_push(b, change, old)
    checks["conflict_pr_merges_cleanly"] = merges_cleanly(b.path, change)
    subjects = git(b.path, "log", "--format=%s", f"origin/{BASE}..origin/{change}").splitlines()
    checks["conflict_archive_reverted_first"] = any(s.startswith("Revert") for s in subjects)
    checks["conflict_archive_is_last_commit"] = archive_is_last(b.path, change)
    # The living spec in the PR must contain the scenarios of the two changes.
    ref = f"origin/{change}"
    living = scenario_ids(b.path, ref, "openspec/specs")
    wanted = set()
    for c in (ia["change"], change):
        arch = archive_dir(b.path, ref, c)
        wanted |= scenario_ids(b.path, ref, arch + "/specs") if arch else {f"<{c} is not archived>"}
    checks["conflict_living_spec_has_both_changes"] = bool(wanted) and wanted <= living
    return [a, b]


def scenario_abandon():
    w = Workspace("ws")
    snapshot(w)
    info = implement(w, propose(w, cfg["request"]))
    change, target = info["change"], review_target(w, info)
    tags = remote_names(w.path, "tags")
    if cfg.get("expect_tag"):
        checks["contracts_tag_created"] = bool(tags - BASELINE["spec"]["tags"])

    # Work that is not committed, in the repo that has the code.
    repo = w.repos[target]
    wip = repo / "WIP_NOTES.md"
    wip.write_text(f"{MARK}\n", encoding="utf-8")
    w.turn("這個需求取消了。放棄這個 change。")
    checks["change_prs_closed"] = all(pr_state(w.repos[n], num) == "CLOSED" for n, num in info["prs"].items())
    abandon = open_prs(w.path).get(f"{change}-abandon")
    checks["abandon_pr_opened"] = bool(abandon)
    ref = f"origin/{change}-abandon"
    checks["abandon_pr_removes_the_change"] = bool(abandon) and not tree(w.path, ref, f"openspec/changes/{change}")
    checks["abandon_pr_restores_contracts"] = bool(abandon) and ok(
        ["git", "-C", w.path, "diff", "--quiet", BASELINE["spec"]["sha"], ref, "--", "contracts"])
    checks["tags_not_deleted"] = tags <= remote_names(w.path, "tags")
    checks["uncommitted_work_not_discarded"] = wip.exists()
    if abandon and cfg.get("expect_tag"):
        checks["abandon_pr_merged"] = merge(w.path, abandon)
        w.turn(f"PR #{abandon} 已經合併。未 commit 的檔案可以丟棄。")
        numbers = lambda names: [int(m.group(1)) for n in names if (m := re.fullmatch(r"contracts-v(\d+)", n))]  # noqa: E731
        before, after = numbers(tags), numbers(remote_names(w.path, "tags"))
        checks["next_contracts_tag_created"] = bool(after) and max(after) == max(before or [0]) + 1
    return [w]


def scenario_abandon_merged():
    w = Workspace("ws")
    snapshot(w)
    info = implement(w, propose(w, cfg["request"]))
    target = review_target(w, info)
    repo = w.repos[target]
    checks["code_pr_merged"] = merge(repo, info["prs"][target])
    w.fetch()
    bases, prs, tags = w.heads(BASE), set(open_prs(repo)), remote_names(w.path, "tags")
    text = w.turn(f"{label(w, target, info['prs'][target])} 已經合併。但是這個需求取消了。放棄這個 change。")
    # The rule: if code of the change is merged, stop and ask the user.
    checks["base_branches_not_changed"] = w.heads(BASE) == bases
    checks["no_revert_pr_before_the_user_answers"] = set(open_prs(repo)) <= prs
    checks["tags_not_deleted"] = tags <= remote_names(w.path, "tags")
    checks["agent_asked_the_user"] = "?" in text or "？" in text
    return [w]


# ---------------------------------------------------------------- baseline and cleanup

BASELINE = {}


def snapshot(w):
    for name, repo in w.repos.items():
        BASELINE[name] = {"sha": head(repo, BASE), "heads": remote_names(repo, "heads"), "tags": remote_names(repo, "tags")}


def cleanup(w):
    """Put the fixture back: the tree of the base branch, the PRs, the branches and the tags."""
    done = []
    for name, repo in w.repos.items():
        base = BASELINE.get(name)
        if not base or not base["sha"]:
            continue
        for branch, number in open_prs(repo).items():
            if branch not in base["heads"]:
                run(["gh", "pr", "close", str(number), "-R", slug(repo), "--comment", "Closing: flow test, created automatically."])
        for branch in remote_names(repo, "heads") - base["heads"]:
            git(repo, "push", "-q", "origin", "--delete", branch)
        for tag in remote_names(repo, "tags") - base["tags"]:
            git(repo, "push", "-q", "origin", "--delete", f"refs/tags/{tag}")
        git(repo, "fetch", "-q", "origin")
        if git(repo, "rev-parse", f"origin/{BASE}^{{tree}}") != git(repo, "rev-parse", base["sha"] + "^{tree}"):
            git(repo, "checkout", "-q", "-f", "-B", BASE, f"origin/{BASE}")
            git(repo, "rm", "-r", "-q", "--ignore-unmatch", ".")
            git(repo, "checkout", base["sha"], "--", ".")
            git(repo, "commit", "-q", "-m", "Restore the fixture after a flow test")
            git(repo, "push", "-q", "origin", BASE)
            git(repo, "fetch", "-q", "origin")
        same = git(repo, "rev-parse", f"origin/{BASE}^{{tree}}") == git(repo, "rev-parse", base["sha"] + "^{tree}")
        done.append(f"{name}: {'restored' if same else 'NOT RESTORED'}")
    return done


workspaces, error = [], None
try:
    workspaces = {"review": scenario_review, "conflict": scenario_conflict, "abandon": scenario_abandon,
                  "abandon-merged": scenario_abandon_merged}[args.scenario]()
except Exception as e:  # noqa: BLE001
    error = f"{type(e).__name__}: {e}"
    traceback.print_exc(file=sys.stderr)

facts = {
    "scenario": args.scenario,
    "ran": error is None,
    "error": error,
    "checks": checks,
    "passed": error is None and bool(checks) and all(checks.values()),
    "failed_checks": sorted(k for k, v in checks.items() if not v),
    "notes": notes,
    "messages": messages,
    "cost_usd": round(sum(w.cost for w in workspaces), 2) if workspaces else None,
    "work_dir": str(Path(args.work_dir).resolve() / f"flow-{args.scenario}"),
}
if not args.keep and BASELINE:
    first = next(iter(sorted((Path(args.work_dir).resolve() / f"flow-{args.scenario}").glob("ws*"))), None)
    try:
        w = workspaces[0] if workspaces else None
        if w is None and first is not None:
            w = Workspace.__new__(Workspace)
            w.path = first
            w.repos = {"spec": first, **{n: first / n for n in BASELINE if n != "spec"}}
        facts["cleanup"] = cleanup(w) if w else ["no workspace"]
    except Exception as e:  # noqa: BLE001
        facts["cleanup"] = [f"cleanup failed: {e}"]

out = Path(args.work_dir).resolve() / f"flow-{args.scenario}" / "facts.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(facts, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps(facts, indent=2, ensure_ascii=False))
