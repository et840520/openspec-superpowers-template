## Change

- Change name:
- PR type: <!-- proposal / last PR (e2e, tasks, archive) / delta update / contracts correction only / other -->
- Proposal link (commit permalink): <!-- not necessary for the proposal PR -->
- contracts_tag:

## Triage

- Category: <!-- behavior change / bug fix that the spec describes / refactoring / dependency upgrade, performance, security, configuration / contracts correction only / documents -->
- Reason:
- Differences that can be observed from outside: <!-- write "none" if there are none -->

## Merge sequence

<!-- for example: contracts tag → backend → frontend → infra → this PR -->

## Checks

- [ ] The result of `python3 tools/check_overlap.py` is below, with an explanation of each overlap
- [ ] `openspec validate --all --strict` passes
- [ ] (last PR) `tools/check_scenarios.py <change>` passes
- [ ] (last PR) All items in `tasks.md` are checked, and the archive is the last commit
- [ ] (last PR) **Merge this PR after all sub-project PRs of the change.** Links to them:
