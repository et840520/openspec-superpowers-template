# Sub-project map
- frontend_code/: <purpose in one sentence>. The build and test commands are in the CLAUDE.md of that directory.
- backend_code/: <purpose in one sentence>. The build and test commands are in the CLAUDE.md of that directory.
- infra_iac/: <purpose in one sentence>. The commands are in the CLAUDE.md of that directory.
- contracts/: OpenAPI and event schemas. e2e/: scenario tests that use more than one sub-project. project_doc/: architecture, ADRs, runbooks.

# Behavior and triage
- "Behavior" is a result that a caller, a user or a different system can observe: API responses,
  error codes and error messages, the lifetime of tokens and sessions, limits, and the data and logs
  that a different system reads. Behavior that the spec does not describe is also behavior.
- A change that makes a conversion of existing data necessary is a behavior change. Logs that are only for debugging are not behavior.
- Response speed is not behavior, unless the spec contains a performance requirement.
- Before you change the behavior of the system, open an OpenSpec change. Start the implementation only after the user merges the proposal PR.
  A reply in the terminal is not an approval. Do not commit directly to main of the spec repo.
- Before you open a change, and before you read or write a file in openspec/changes/, read .claude/rules/change-flow.md.
  While you work on a change, read it again if its text is not in your context (for example, after /compact).
- If you are not sure that the behavior changes, ask the user first.

# When a change is not necessary
- Bug fix, and the spec describes the correct behavior: write a failing test, fix, verify. If the spec does not describe it, open a change and add the behavior with ADDED.
- Refactoring with no behavior change: do not change the spec. All tests must pass. If the behavior changes, remove the difference. If you cannot remove it, open a change.
- Dependency upgrade, performance tuning, security patch, configuration value change: first make a list of the differences that can be observed from outside. No difference: use the refactoring rule. A difference: open a change.
- A correction of contracts/ only, to agree with the current behavior: no change is necessary. The user must approve it. Merge it and tag it independently.
- Documents, typos, comments, and frontend text that is not in the spec, in contracts/ or in a test assertion: edit directly.
- A feature flag does not need a change. The behavior that it controls must be part of an approved change.

# When a change is mandatory
- You change behavior that the spec does not describe: write the new behavior as an ADDED requirement.
- You remove an endpoint or a function: first make sure that it has no callers.
- An urgent patch that changes behavior: the approval step stays mandatory.
  Open the proposal PR immediately. Do not ask the user first.

# Superpowers
- After brainstorming, call openspec-propose. Write the result as a proposal and a delta.
  Do not write a design doc in docs/superpowers/specs/. Do not do the builder check. Do not call writing-plans directly.
- A large change has work in 2 or more sub-projects, or more than 8 items in tasks.md. Use writing-plans only for a large change.
- For a small change, do not call writing-plans, executing-plans or subagent-driven-development.
  Do the items of tasks.md in sequence. Use test-driven-development for each item.
- If you find an error in the delta or in contracts/: stop all tasks and ask the user. Do not make a ruling yourself.
- Do not use using-git-worktrees. Do not create a worktree. Push and open a PR only. Do not do a local merge.

# Sub-projects
- Write behavior specifications only in openspec/specs/. contracts/ is the source of truth for interfaces.
- .gitignore excludes the sub-projects. When you search for code, the path must point to a sub-project directory of repos.yaml.
  A search from the root directory with no result does not show that the code does not exist.
- Do git, tests, code review and finishing-a-development-branch in the directory of each repo, one repo at a time.
- One workspace has only one change in work at a time. For a parallel change, create a new workspace with bootstrap.sh.
