---
paths:
  - "openspec/changes/**"
---
# Proposal
- When you propose, run tools/check_overlap.py. Compare the delta with each requirement of the same capability in the living spec.
  If there is an overlap or a contradiction, tell the user first.
- A MODIFIED requirement in the delta must contain the full requirement, with all the current scenarios.
- Each scenario has an ID. The ID of a new scenario is the change name in upper case and a sequence number:
  change add-login gives ADD-LOGIN-1, ADD-LOGIN-2. A scenario that is in the living spec keeps its ID.
- Each item in tasks.md names its sub-project. Put a scenario that uses more than one sub-project in an e2e item.
- The branch of the proposal PR is <change>-proposal. The PR contains the proposal, the delta, tasks.md and the changes to contracts/.
  The proposal has a line contracts_tag that gives the tag to create after the merge.
  The tag is contracts-v<n>. The first tag is contracts-v1. Each subsequent tag adds 1 to the largest number.
  If the change does not change contracts/, contracts_tag is none.
- For a large change, the proposal PR also contains design.md with the technical decisions.
  The user approves the decisions together with the proposal.
- A change to contracts/ must be backward compatible: all client tests of the previous tag pass with the new backend,
  no field is removed, and no required request field is added.
  If this is not possible, use a feature flag, with one scenario for the flag on and one for the flag off.

# Implementation
- After the proposal PR is merged, create the contracts tag first. If contracts_tag is none, do not create a tag.
- Default sequence: contracts → backend → frontend → infra. The merge sequence is the same.
- If you change the sequence of tasks.md, write the reason. A new task increases the scope: ask the user first.
- For each task, write a failing test first. The test name contains the scenario ID with underscores: ADD_LOGIN_1.
  A scenario that describes behavior that does not change can pass immediately. Mark it "regression guard" in tasks.md.
- For a large change, save the plan in openspec/changes/<change>/plan.md.
  Make the plan only from tasks.md, the delta and design.md. Do not increase the scope. Check each item in tasks.md when it is completed.
- A change to the delta needs a separate PR from a branch with a name that ends in -proposal. Do the proposal checks again. Continue only after the user merges it.

# Verification and archive
- Run the full tests and the e2e tests. Then run tools/check_scenarios.py <change>.
- Before the archive, call requesting-code-review. Give the delta as the requirements. Fix the findings that are correct.
- Make sure that all items in tasks.md are checked. Then call openspec-archive-change.
  Do the archive with `openspec archive <change> -y`. Do not edit the living spec or move the directory manually.
- The archive is the last commit on the branch <change> of the spec repo. That branch also contains the e2e tests and the checked tasks.md.
  After the archive, run tools/check_overlap.py and `openspec validate --all --strict`.

# PRs
- Open all PRs of the change at the same time: one PR in each sub-project, and the <change> PR in the spec repo. Then stop.
  Do not wait for the sub-project PRs to merge before you open the spec repo PR.
- The branch name and the PR title are the change name.
- Each PR description links to the proposal with a commit permalink, and has links to the other PRs of the change.
  It gives the triage category, the reason and the merge sequence. The spec repo PR merges last.
- If a review changes the behavior, stop. A change to the delta needs a -proposal PR. Continue only after the user merges it.
  Then update the code and the tests in the sub-project PRs with new commits.
  Then update the archive in the spec repo PR: revert the archive commit, merge main into the branch <change>, and do the archive again.
- If a review does not change the behavior, add the commits to the PR. A commit of this type can come after the archive. Do not do the archive again.
- If the spec repo PR has a conflict with main, use the same steps: revert the archive commit, merge main into the branch <change>, and do the archive again.
  Do not solve a conflict in the living spec manually.
- Do not use a force push. Add commits to the branch.
- After the last PR is merged, run tools/check_overlap.py. A stale delta needs a separate PR to update it. The user merges that PR.

# Abandon a change
- Only the user can decide to abandon a change.
- Before you discard work that is not committed, give the list of that work to the user.
- Close each open PR of the change. Add a comment that gives the reason.
- If the proposal is merged, open one PR from the branch <change>-abandon in the spec repo.
  It removes openspec/changes/<change>/ and the changes that the change made to contracts/. The user merges it.
- Do not delete a tag that is pushed. After the abandon PR is merged, create the subsequent contracts tag.
- If code of the change is merged in a sub-project, stop and ask the user. That code needs a separate revert PR.
