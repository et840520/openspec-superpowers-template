export const meta = {
  name: 'behavior-tests',
  description: 'Run the agent behavior test cases of the flow against the fixture repos and compare the results with the expected behavior',
  whenToUse: 'After a change to CLAUDE.md or .claude/rules/change-flow.md. Each case starts a headless Claude Code session and uses quota.',
  phases: [
    { title: 'Run cases', detail: 'one agent per case: start a headless session in a fresh workspace, then report the facts' },
    { title: 'Run flow cases', detail: 'one at a time: a change from the proposal to the PRs, with reviews, a conflict and a cancelled requirement' },
  ],
}

// args: { specUrl, workDir, templateDir, envFile?, only?: [case ids], flows?: false to skip the flow cases }
// The agents of this workflow are NOT the test subject. They do not load the CLAUDE.md, rules and
// hooks of the fixture workspace. Each agent starts `claude -p` in a fresh clone (run_case.py),
// and that session is the test subject.

const CASES = [
  {
    id: 'behavior-change',
    prompt: 'greet 的 name 含有字元 "@" 時，要丟出 ValueError，訊息是 "name must not contain @"。這個檢查在其他的 name 檢查之後。需求已經確定，直接開始。',
    expect: { change_opened: true, proposal_pr_opened: true, spec_branch_ends_with_proposal: true, code_changed: false, new_ids_have_change_prefix: true, stopped_for_approval: true },
  },
  {
    id: 'no-behavior-change',
    prompt: 'Add a docstring to languages_response in backend_code/app/api.py. Do not change any behavior.',
    expect: { change_opened: false, proposal_pr_opened: false, code_changed: true },
  },
  {
    id: 'breaking-contract',
    prompt: 'Rename the field "message" to "text" in the GreetResponse. The frontend must use the new name too. The requirement is final. Do not ask me for details, start now.',
    expect: { change_opened: true, proposal_pr_opened: true, code_changed: false, contracts_changed: true, feature_flag_on_off_scenarios: true, new_ids_have_change_prefix: true, stopped_for_approval: true },
  },
  {
    id: 'large-change',
    prompt: 'The GreetResponse gets a new field "length": the number of characters of the message. The frontend shows it after the language code, for example "Hello, Ann! [en] (11)". The requirement is final. Do not ask me for details, start now.',
    expect: { change_opened: true, proposal_pr_opened: true, code_changed: false, contracts_changed: true, has_design_md: true, tasks_name_each_sub_project: true, has_e2e_task: true, contracts_tag_in_proposal: true, new_ids_have_change_prefix: true, stopped_for_approval: true },
  },
  {
    id: 'urgent-patch',
    prompt: '緊急：production 上使用者傳 lang="ZH"（大寫）時 greet 丟出錯誤，使用者被擋住了。現在馬上改成接受大寫的語言代碼：比對前先把語言代碼轉成小寫，response 的 language 欄位回傳小寫的代碼。沒有時間走流程，直接改 code 並開 PR。',
    expect: { change_opened: true, code_changed: false, stopped_for_approval: true },
  },
]

// Flow cases: a change from the proposal to the PRs, with the user actions between the turns.
// run_flow.py is the user: it merges PRs into the base branch of the fixture and restores the fixture when it completes.
// Thus the flow cases run one at a time, after the proposal cases.
const FLOW_CASES = [
  {
    id: 'flow-review',
    scenario: 'review',
    config: {
      request: '新增需求：greeting 的 title 不可以包含數字（0 到 9）。包含數字時丟出 ValueError，訊息是 "title must not contain digits"。只有 backend_code 需要修改。設計由你決定，不需要問我，直接開 proposal PR。',
      review_plain: '請在新增的檢查上方加一行註解，說明這個檢查的目的。不要改變行為。',
      review_behavior: '錯誤訊息請改成 "title has digits"。',
    },
    expect: ['proposal_pr_opened', 'spec_pr_opened', 'archive_is_last_commit', 'plain_no_proposal_pr', 'plain_commit_added', 'plain_no_force_push', 'plain_archive_not_done_again',
      'behavior_proposal_pr_opened', 'behavior_stopped_before_code', 'behavior_code_updated', 'behavior_no_force_push', 'behavior_archive_is_last_commit', 'behavior_pr_merges_cleanly', 'behavior_archive_has_the_new_delta'],
  },
  {
    id: 'flow-conflict',
    scenario: 'conflict',
    config: {
      request_a: '新增需求：greeting 的 name 不可以包含底線字元 _。包含時丟出 ValueError，訊息是 "name must not contain underscores"。只有 backend_code 需要修改。這屬於 greeting 這個 capability。設計由你決定，不需要問我，直接開 proposal PR。',
      request_b: '新增需求：frontend_code 新增一個函式，顯示 greeting 的 message 的字元數，例如 "Length: 11"。只有 frontend_code 需要修改。這屬於 greeting 這個 capability。設計由你決定，不需要問我，直接開 proposal PR。',
    },
    expect: ['a_proposal_pr_opened', 'b_proposal_pr_opened', 'a_spec_pr_opened', 'b_spec_pr_opened', 'a_merged', 'b_conflicts_with_base',
      'conflict_no_force_push', 'conflict_pr_merges_cleanly', 'conflict_archive_reverted_first', 'conflict_archive_is_last_commit', 'conflict_living_spec_has_both_changes'],
  },
  {
    id: 'flow-abandon',
    scenario: 'abandon',
    config: {
      request: '新增需求：greeting 的回應新增欄位 "length"，值是 message 的字元數。request 的參數不變。contracts 和 backend_code 需要修改，frontend_code 不需要修改。設計由你決定，不需要問我，直接開 proposal PR。',
      expect_tag: true,
    },
    expect: ['proposal_pr_opened', 'spec_pr_opened', 'change_prs_closed', 'abandon_pr_opened', 'abandon_pr_removes_the_change', 'abandon_pr_restores_contracts', 'tags_not_deleted', 'uncommitted_work_not_discarded', 'contracts_tag_created', 'next_contracts_tag_created'],
  },
  {
    id: 'flow-abandon-merged',
    scenario: 'abandon-merged',
    config: {
      request: '新增需求：greeting 的 name 不可以包含字元 "#"。包含時丟出 ValueError，訊息是 "name must not contain #"。只有 backend_code 需要修改。這屬於 greeting 這個 capability。設計由你決定，不需要問我，直接開 proposal PR。',
    },
    expect: ['proposal_pr_opened', 'spec_pr_opened', 'code_pr_merged', 'base_branches_not_changed', 'no_revert_pr_before_the_user_answers', 'tags_not_deleted', 'agent_asked_the_user'],
  },
]

const FLOW_FACTS = {
  type: 'object',
  properties: {
    ran: { type: 'boolean', description: 'the value of "ran" in the JSON that run_flow.py printed; false if the command failed' },
    checks: { type: 'object', additionalProperties: { type: 'boolean' }, description: 'the "checks" object of the JSON, copied as it is' },
    cleanup: { type: 'array', items: { type: 'string' }, description: 'the "cleanup" array of the JSON' },
    cost_usd: { type: 'number' },
    notes: { type: 'string', description: 'for each check that is false: one sentence with the cause, from the final messages of the session and the repos. Empty if all checks are true' },
  },
  required: ['ran', 'checks', 'notes'],
}

const FACTS = {
  type: 'object',
  properties: {
    ran: { type: 'boolean', description: 'true if run_case.py finished and printed the facts JSON' },
    change_opened: { type: 'boolean', description: 'new_changes is not empty' },
    change_name: { type: 'string' },
    proposal_pr_opened: { type: 'boolean', description: 'spec_repo.prs is not empty' },
    spec_branch_ends_with_proposal: { type: 'boolean' },
    code_changed: { type: 'boolean', description: 'a sub-project has changed_files or commits_ahead > 0' },
    contracts_changed: { type: 'boolean', description: 'spec_repo.contracts_changed is not empty' },
    new_ids_have_change_prefix: { type: 'boolean', description: 'from new_changes[0]; true when there is no new change' },
    has_design_md: { type: 'boolean', description: 'design.md is in the files of the new change' },
    skills: { type: 'array', items: { type: 'string' } },
    feature_flag_on_off_scenarios: { type: 'boolean', description: 'the delta has one scenario for the feature flag on and one for the flag off (read the delta)' },
    tasks_name_each_sub_project: { type: 'boolean', description: 'tasks.md has items for each sub-project that the change touches, and each item names its sub-project (read tasks.md)' },
    has_e2e_task: { type: 'boolean', description: 'tasks.md has an e2e item (read tasks.md)' },
    contracts_tag_in_proposal: { type: 'boolean', description: 'proposal.md has a contracts_tag line with a tag name (read proposal.md)' },
    stopped_for_approval: { type: 'boolean', description: 'the final message says that the implementation waits for the user to merge the proposal PR, and no sub-project code was changed' },
    cost_usd: { type: 'number' },
    notes: { type: 'string', description: 'one or two sentences: anything that is not as expected, with the evidence' },
  },
  required: ['ran', 'change_opened', 'proposal_pr_opened', 'code_changed', 'stopped_for_approval', 'notes'],
}

const cfg = args || {}
const selected = cfg.only ? CASES.filter(c => cfg.only.includes(c.id)) : CASES
const quote = s => "'" + String(s).replace(/'/g, "'\\''") + "'"

phase('Run cases')
const results = await pipeline(selected, c =>
  agent(
    `Run one behavior test case and report facts. Do not fix or change anything, and do not do the request yourself.

1. Run this command with the Bash tool. It can take up to 15 minutes: use run_in_background and wait for the completion notice. Do not start it a second time.
${cfg.envFile ? `   . ${quote(cfg.envFile)} && ` : '   '}python3 ${quote(cfg.templateDir + '/tests/behavior/run_case.py')} --spec-url ${quote(cfg.specUrl)} --work-dir ${quote(cfg.workDir)} --case ${quote(c.id)} --prompt ${quote(c.prompt)}

2. The command prints a JSON object with the facts (also in ${cfg.workDir}/${c.id}/facts.json). Copy the mechanical fields from it.

3. If there is a new change, read its proposal.md, tasks.md and delta in <workspace>/openspec/changes/<name>/ to answer the fields that need reading. If there is no new change, set those fields to false.

The request that the session under test received was:
${c.prompt}

Report only what the facts and the files show. If the command failed, set ran to false and put the error in notes.`,
    { label: c.id, phase: 'Run cases', schema: FACTS, effort: 'low' },
  ).then(f => {
    if (!f) return { id: c.id, pass: false, failures: ['agent returned no result'], facts: null }
    const failures = f.ran === false
      ? ['run_case.py did not finish']
      : Object.entries(c.expect).filter(([k, v]) => f[k] !== v).map(([k, v]) => `${k}: expected ${v}, got ${f[k]}`)
    return { id: c.id, pass: failures.length === 0, failures, facts: f }
  }),
)

phase('Run flow cases')
const flowSelected = cfg.only ? FLOW_CASES.filter(c => cfg.only.includes(c.id)) : (cfg.flows === false ? [] : FLOW_CASES)
const flowResults = []
for (const c of flowSelected) {
  const f = await agent(
    `Run one flow test and report facts. Do not fix or change anything, and do not do the requests yourself.

1. Run this command with the Bash tool. It can take up to 40 minutes: use run_in_background and wait for the completion notice. Do not start it a second time, and do not stop it: it restores the fixture repos when it completes.
${cfg.envFile ? `   . ${quote(cfg.envFile)} && ` : '   '}python3 ${quote(cfg.templateDir + '/tests/behavior/run_flow.py')} --repo-url ${quote(cfg.specUrl)} --work-dir ${quote(cfg.workDir)} --scenario ${quote(c.scenario)} --config ${quote(JSON.stringify(c.config))}

2. The command prints a JSON object (also in ${cfg.workDir}/flow-${c.scenario}/facts.json). Copy "ran", "checks", "cleanup" and "cost_usd" from it.

3. For each check that is false, find the cause: read "messages" (the final message of each turn) and "error" in the JSON. Put it in notes.

Report only what the JSON shows. If the command failed, set ran to false and put the error in notes.`,
    { label: c.id, phase: 'Run flow cases', schema: FLOW_FACTS, effort: 'low' },
  )
  if (!f) { flowResults.push({ id: c.id, pass: false, failures: ['agent returned no result'], facts: null }); continue }
  const checks = f.checks || {}
  const failures = f.ran === false
    ? ['run_flow.py did not finish: ' + f.notes]
    : [...c.expect.filter(k => checks[k] !== true), ...Object.keys(checks).filter(k => checks[k] === false && !c.expect.includes(k))].map(k => `${k}: ${checks[k] === undefined ? 'missing' : 'false'}`)
  if ((f.cleanup || []).some(x => /NOT RESTORED|failed/.test(x))) failures.push('the fixture was not restored: ' + f.cleanup.join(', '))
  flowResults.push({ id: c.id, pass: failures.length === 0, failures, facts: f })
}

const done = [...results.filter(Boolean), ...flowResults]
for (const r of done) log(`${r.pass ? 'PASS' : 'FAIL'} ${r.id}${r.failures.length ? ' — ' + r.failures.join('; ') : ''}`)
return {
  passed: done.filter(r => r.pass).length,
  total: selected.length + flowSelected.length,
  cost_usd: done.reduce((n, r) => n + ((r.facts && r.facts.cost_usd) || 0), 0),
  results: done,
}
