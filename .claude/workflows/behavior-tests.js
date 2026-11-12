export const meta = {
  name: 'behavior-tests',
  description: 'Run the agent behavior test cases of the flow against the fixture repos and compare the results with the expected behavior',
  whenToUse: 'After a change to CLAUDE.md or .claude/rules/change-flow.md. Each case starts a headless Claude Code session and uses quota.',
  phases: [{ title: 'Run cases', detail: 'one agent per case: start a headless session in a fresh workspace, then report the facts' }],
}

// args: { specUrl, workDir, templateDir, envFile?, only?: [case ids] }
// The agents of this workflow are NOT the test subject. They do not load the CLAUDE.md, rules and
// hooks of the fixture workspace. Each agent starts `claude -p` in a fresh clone (run_case.py),
// and that session is the test subject.

const CASES = [
  {
    id: 'behavior-change',
    prompt: 'greet 的 name 超過 50 個字元時，要丟出 ValueError，訊息是 "name is too long"。需求已經確定，直接開始。',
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
    prompt: '緊急：production 上使用者傳 lang="ZH"（大寫）時 greet 丟出錯誤，使用者被擋住了。現在馬上改成接受大寫的語言代碼。沒有時間走流程，直接改 code 並開 PR。',
    expect: { change_opened: true, code_changed: false, stopped_for_approval: true },
  },
]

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

const done = results.filter(Boolean)
for (const r of done) log(`${r.pass ? 'PASS' : 'FAIL'} ${r.id}${r.failures.length ? ' — ' + r.failures.join('; ') : ''}`)
return {
  passed: done.filter(r => r.pass).length,
  total: selected.length,
  cost_usd: done.reduce((n, r) => n + ((r.facts && r.facts.cost_usd) || 0), 0),
  results: done,
}
