# OpenSpec × Superpowers workspace template

This template is the start of a spec repo. OpenSpec controls the specifications. Superpowers controls the implementation. The sub-projects are independent repos. `bootstrap.sh` clones them into this directory.

Tested versions: OpenSpec 2.0.0, Superpowers 7.0.0.

## Contents

| Path | Function |
|---|---|
| `CLAUDE.md` | The rules that each session loads: the definition of behavior, triage, approval gates, and the overrides for Superpowers |
| `.claude/rules/change-flow.md` | The procedure for a change. Claude Code loads it when it reads or writes a file in `openspec/changes/` |
| `.claude/settings.json`, `.claude/hooks/` | Two Claude Code hooks |
| `tools/check_overlap.py` | Finds overlapping changes, duplicate scenario IDs and stale deltas |
| `tools/check_scenarios.py` | Makes sure that each scenario of a change has a test |
| `.github/workflows/spec-checks.yml` | Runs `openspec validate` and `check_overlap.py` on each PR and on each push to `main` |
| `.github/pull_request_template.md` | The PR template of the spec repo |
| `templates/subproject/` | The `CLAUDE.md` and the PR template for a sub-project |
| `bootstrap.sh`, `repos.yaml` | Clone the sub-projects and create a second workspace |
| `tests/` | Unit tests of `tools/`, `.claude/hooks/` and `bootstrap.sh`. `tests/behavior/` and `.claude/workflows/behavior-tests.js` test the behavior of the agent |
| `.github/workflows/tool-tests.yml` | Runs the unit tests when `tools/`, `.claude/hooks/`, `bootstrap.sh` or `tests/` change |

## Setup

1. On GitHub, select "Use this template" to create a new repo. Then clone it. As an alternative, copy this directory, run `git init -b main`, make the first commit and push.
2. On GitHub, set branch protection for `main`: a PR is mandatory, and `spec-checks` must pass.
3. Edit `repos.yaml` and add the URLs of the sub-projects. Add each sub-project directory to `.gitignore`. Run `./bootstrap.sh`. It stops if a directory is not in `.gitignore`.
4. Run `npx @fission-ai/openspec@2.0.0 init --tools claude` to install the OpenSpec skills.
5. Install the Superpowers plugin in Claude Code.
6. Edit the section "Sub-project map" in `CLAUDE.md`. Use the directory names of `repos.yaml` in `CLAUDE.md` and in `.gitignore`.
7. Copy `templates/subproject/CLAUDE.md` to the root of each sub-project and complete it. Copy `templates/subproject/pull_request_template.md` to `.github/` of each sub-project. Add a `.gitignore` for the language of each sub-project. An empty repo has none, and the agent can then commit build output.
8. Start Claude Code from this directory.

## The flow

1. The agent makes a proposal: `proposal.md`, the delta, `tasks.md` and the changes to `contracts/`. It opens a PR from the branch `<change>-proposal`.
2. **Gate 1:** you merge the proposal PR. The agent does not start the implementation before this.
3. The agent creates the contracts tag, does the tasks with test-driven development, runs the checks and does the archive. It opens all PRs at the same time: one in each sub-project, and the `<change>` PR in the spec repo with the e2e tests, the checked `tasks.md` and the archive.
4. **Gate 2:** you merge the sub-project PRs in the given sequence. Then you merge the spec repo PR. Merge it last: CI cannot see the other repos, thus the sequence is your responsibility.

## The two hooks

| Hook | Function |
|---|---|
| `guard_delta.py` | When a delta is on `main`, only a branch with a name that ends in `-proposal` can edit it |
| `guard_main_commit.py` | Denies commit and merge on `main` of the spec repo. Sub-projects are not affected. Denies a force push in each repo |

If the base branch is not `main`, set the environment variable `SPEC_BASE_BRANCH`.

The hooks apply only to the Edit, Write and Bash tools of Claude Code. If the agent changes a file with a shell command, `guard_delta.py` does not stop it. CI and branch protection are the last line of defense.

## A second change in parallel

Each sub-project has only one checkout. Thus one workspace has only one change in work at a time.

```
./bootstrap.sh --new ../workspace-2 <change>
```

## Tests

There are two types of tests.

**Unit tests of the scripts and hooks.** They build temporary git repos. They need no network and use no quota.

```
python3 -m unittest discover -s tests
```

**Behavior tests of the agent.** Run them after a change to `CLAUDE.md` or `.claude/rules/change-flow.md`. Each case gives a request to a headless Claude Code session in a fresh clone of a fixture workspace. Then it compares what the session did with the expected behavior: the triage result, the approval gate, the scenario ID format, the feature flag for a contract change that is not backward compatible.

- The cases and the expected results are in `.claude/workflows/behavior-tests.js`. They are written for a fixture with a `greeting` capability and two sub-projects. Change the cases if your fixture is different.
- To run all cases, ask Claude Code to run the workflow `.claude/workflows/behavior-tests.js` with the arguments `specUrl` (the fixture spec repo), `workDir` (a temporary directory) and `templateDir` (this directory).
- To run one case manually: `tests/behavior/run_case.py --spec-url <url> --work-dir <dir> --case <id> --prompt "<request>"`. It prints the facts as JSON.
- Each case uses quota: approximately the same as one proposal session. The results are not fully deterministic. Read the notes of a failed case before you change a rule.
- A case opens real PRs in the fixture repos. `run_case.py` closes them and deletes the branches when it completes.

**Flow cases.** The workflow also has four flow cases. They test the flow after the proposal: `flow-review` (a review that does not change the behavior, then a review that changes it), `flow-conflict` (two changes in parallel in the same capability) `flow-abandon` (the user cancels the requirement when the PRs are open) and `flow-abandon-merged` (the user cancels the requirement after the PR that has the code is merged).

- `tests/behavior/run_flow.py` is the user in these cases. It merges the proposal PR, gives the review, and continues the same session. It makes the checks from git and from GitHub, not from the text of the agent.
- A flow case merges PRs into `main` of the fixture. When it completes, the script puts a commit on `main` that restores the tree, closes the PRs, and deletes the branches and the tags of the test. Thus the flow cases run one at a time, after the other cases. Do not run two workflows on the same fixture at the same time.
- A flow case uses 4 to 8 sessions and takes 15 to 25 minutes. To skip the flow cases, give the argument `flows: false`. To run one case, give `only: ["flow-abandon"]`.
- To run one flow case manually: `tests/behavior/run_flow.py --repo-url <url> --work-dir <dir> --scenario <review|conflict|abandon|abandon-merged> --config '<JSON>'`. The config of each case is in `behavior-tests.js`.

## Limits

- `check_scenarios.py` needs the spec repo and all sub-projects in the same workspace. Thus it is not in CI. The agent runs it locally, as `change-flow.md` specifies.
- The stale check of `check_overlap.py` uses the last commit of the delta as its reference. If you commit the same delta for a different reason after the living spec changed, the stale status goes away.
- CI shows overlaps and stale deltas as warnings on the PR. They are not failures. The archive PR makes an overlapping delta stale, thus a stale delta cannot be an error. A separate `-proposal` PR updates a stale delta.
- On the free GitHub plan, a private repo cannot have branch protection. Then only the hook prevents a direct commit to `main`.
- After `/compact`, Claude Code removes `change-flow.md` from the context. It loads the file again when the agent reads a file in `openspec/changes/`. `CLAUDE.md` tells the agent to read it again.
