export const meta = {
  name: 'agentic-implement',
  description: 'Takes an approved architecture.md to verified code with the native agentic-implement workflow (baseline, acceptance tests by an agent that does not implement, parallel packages that write only their own files, verification, review on two axes, QA, capped fixes and documentation).',
  phases: [
    { title: 'Prepare', detail: 'pipeline-plan: waves, packages, acceptance and the fix limit' },
    { title: 'Baseline', detail: 'build, types, lint, tests and security before any change' },
    { title: 'Wave 0', detail: 'the test-author writes the acceptance tests; they must be red; the test-auditor checks they are not weak' },
    { title: 'Waves', detail: 'implementers in parallel per wave, with ownership checked' },
    { title: 'Verification', detail: 'build, types, lint, tests, security and green acceptance' },
    { title: 'Review', detail: 'reviewer and adversarial verification of what blocks' },
    { title: 'QA', detail: 'exploratory tests beyond the acceptance criteria' },
    { title: 'Fixes', detail: 'each defect goes back to its package, with a cycle limit' },
    { title: 'Documentation', detail: 'code map, doc-updater and a check of links and paths' },
  ] }
// Optional input: args = { start_wave: N } to resume from a wave (skips wave 0).
// No shell, no disk: the gatekeeper runs agentic.py, several steps at a time (`seq a + b`), under the same hooks.
// Schemas, prompts and routing mirror pipeline-spec.json (also run-pipeline's); test_workflow.mjs checks it.
const opts = args || {}
const startWave = /^\d+$/.test(String(opts.start_wave ?? '')) ? Number(opts.start_wave) : null  // 2 or "2"
const onlyWps = startWave === null || !Array.isArray(opts.only_wps) ? [] : opts.only_wps.filter(w => /^[\w-]+$/.test(w))
// Design 0091 (#291): with start_wave, amended_acs reruns wave 0 for those criteria only, red and audited.
const amended = startWave === null || !Array.isArray(opts.amended_acs) ? []
  : opts.amended_acs.filter(a => /^AC-\d+$/.test(a))
const [AMEND, SCOPE] = amended.length
  ? [' --amended', ` Only these amended criteria are in scope: ${amended.join(', ')}.`] : ['', '']
const openCommand = (wave, fixing) => `open-stage ${wave}` +  // relaunch (design 0077): pipeline_parts twin
  (!fixing && wave === startWave && onlyWps.length ? ` --only ${onlyWps.join(',')}` : '')
const firstWaveOnly = byWave => !onlyWps.length || startWave === null || !byWave[startWave] ? byWave
  : { ...byWave, [startWave]: byWave[startWave].filter(wp => onlyWps.includes(wp)) }
// The root /implement passes: every gate runs from it, whatever the gatekeeper's inherited directory (design 0069).
const rootArg = typeof opts.root === 'string' ? opts.root : ''
const ROOT = /^(\/|[A-Za-z]:[\\/])/.test(rootArg) && !rootArg.includes('"') ? rootArg : null
const AGENTIC = ROOT ? `cd "${ROOT}" && python3 .claude/bin/agentic.py` : 'python3 .claude/bin/agentic.py'
const obj = (required, properties) => ({ type: 'object', required, properties })
const oneOf = (...words) => ({ type: 'string', enum: words }), list = items => ({ type: 'array', items })
const TEXT = { type: 'string' }, WHOLE = { type: 'integer' }, FLAG = { type: 'boolean' }, TEXTS = list(TEXT)
const MAYBE_TEXT = { type: ['string', 'null'] }, PASS_FAIL = oneOf('PASS', 'FAIL'), WRITTEN = oneOf('DONE', 'BLOCKER')
const GATE_SCHEMA = obj(['exit_code', 'output'], { exit_code: WHOLE, output: TEXT })
// What happens to a finding: floor never ships, reflex blocks unless the plan waives it, finish never blocks. Its four
// parts: problem, evidence (the concrete case), fix and if_skipped. not_checked: what the agent skipped, or a risk.
const JUDGE_TIER = oneOf('floor', 'finish'), SEVERITY = oneOf('critical', 'high', 'medium', 'low')
const FOUND = { wp: TEXT, file: TEXT, line: WHOLE, problem: TEXT, evidence: TEXT }, FIX = { fix: TEXT, if_skipped: TEXT }
const PROVENANCE = oneOf('read', 'inferred')
// A claim the code alone cannot settle: no severity, never blocks, the person checks the fact.
const NEEDS_VALIDATION = list(obj(['wp', 'file', 'kind', 'claim', 'fact', 'how_to_check'], { wp: TEXT, file: TEXT,
  line: WHOLE, kind: oneOf('external', 'unchanged_code'), claim: TEXT, fact: TEXT, how_to_check: TEXT }))
const AT_SCHEMA = obj(['status', 'coverage', 'blocker', 'not_checked'], { status: WRITTEN,
  coverage: list(obj(['ac', 'tests'], { ac: TEXT, tests: TEXTS })), blocker: MAYBE_TEXT, not_checked: TEXTS })
const REPORT_SCHEMA = obj(['status', 'wp', 'files', 'checks', 'internal_decisions', 'blocker', 'not_checked',
  'concerns', 'missing_context'], { status: oneOf('DONE', 'DONE_WITH_CONCERNS', 'NEEDS_CONTEXT', 'BLOCKED'),
  wp: { type: 'string', pattern: '^WP-[0-9]+$' }, files: TEXTS,
  checks: list(obj(['command', 'passed'], { command: TEXT, passed: FLAG, detail: TEXT })), internal_decisions: TEXTS,
  blocker: { type: ['object', 'null'], required: ['missing', 'section'], properties: { missing: TEXT, section: TEXT,
    options: TEXTS, in: oneOf('design', 'acceptance', 'flaky', 'package') } }, not_checked: TEXTS, concerns: TEXTS,
  missing_context: { type: ['object', 'null'], required: ['what', 'section'], properties: { what: TEXT, section: TEXT } } })
const AUDIT_SCHEMA = obj(['status', 'findings', 'not_checked'], { status: PASS_FAIL, findings: list(
  obj(['tier', 'severity', 'wp', 'file', 'problem', 'evidence'], { tier: JUDGE_TIER, severity: SEVERITY, ...FOUND })),
  not_checked: TEXTS })
const REVIEW_SCHEMA = obj(['status', 'findings', 'needs_validation', 'not_checked'], { status: PASS_FAIL,
  findings: list(obj(['tier', 'severity', 'provenance', 'wp', 'file', 'problem', 'evidence', 'fix', 'if_skipped'],
    { tier: JUDGE_TIER, severity: SEVERITY, ...FOUND, ...FIX, provenance: PROVENANCE })),
  needs_validation: NEEDS_VALIDATION, not_checked: TEXTS, diffs_read: TEXTS,  // the diff files read whole (0078)
  failure_paths: list(obj(['read', 'verdict', 'file'], { read: TEXT, verdict: TEXT, file: TEXT, line: WHOLE })),
  concern_verdicts: list(obj(['id', 'verdict', 'evidence'], { id: TEXT, verdict: oneOf('confirmed', 'dismissed'), evidence: TEXT })) })
// The Standards axis: breaches of a written rule (reflex) and notes (finish); "axis" tells its report from the others.
const STANDARDS_SCHEMA = obj(['status', 'axis', 'findings', 'not_checked'], { status: PASS_FAIL, axis: oneOf('standards'),
  findings: list(obj(['tier', 'rule', 'provenance', 'wp', 'file', 'problem', 'evidence', 'fix', 'if_skipped'],
    { tier: oneOf('reflex', 'finish'), rule: TEXT, provenance: PROVENANCE, ...FOUND, ...FIX, layout: FLAG })),
  not_checked: TEXTS, diffs_read: TEXTS })
const VERDICT_SCHEMA = obj(['is_real', 'confidence', 'reasoning'], { is_real: FLAG,
  confidence: { type: 'number', minimum: 0, maximum: 1 }, reasoning: TEXT })
// Optional: blocker_kind, not_run (the environment refused it), red_tests (red on purpose, 0036), guide_steps (0057).
const QA_SCHEMA = obj(['status', 'plan', 'defects', 'gaps', 'needs_validation'], {
  status: oneOf('PASS', 'FAIL', 'BLOCKER'), plan: TEXTS,
  defects: list(obj(['tier', 'id', 'severity', 'wp', 'kind', 'section', 'repro', 'fix', 'if_skipped'], { tier: JUDGE_TIER,
    id: TEXT, severity: SEVERITY, wp: TEXT, kind: oneOf('implementation', 'design'), section: TEXT, repro: TEXT, ...FIX })),
  gaps: list(obj(['gap', 'evidence'], { gap: TEXT, evidence: MAYBE_TEXT })), needs_validation: NEEDS_VALIDATION,
  blocker_kind: oneOf('environment', 'design'), not_run: TEXTS, red_tests: list(obj(['test'], { test: TEXT, defect: TEXT })),
  guide_steps: list(obj(['step', 'ran'], { guide: TEXT, step: TEXT, ran: FLAG, passed: FLAG, evidence: TEXT, defect: TEXT })) })
// A re-review: one verdict per fingerprint it was given; anything new is recorded and never reopens the fix.
const RE_REVIEW_SCHEMA = obj(['status', 'verdicts', 'new_findings', 'not_checked'], { status: PASS_FAIL,
  verdicts: list(obj(['fingerprint', 'verdict', 'evidence'], { fingerprint: TEXT, verdict: oneOf('ADDRESSED', 'NOT_ADDRESSED'),
    evidence: TEXT })), new_findings: list(obj(['tier', 'wp', 'file', 'problem', 'evidence'], {
    tier: oneOf('floor', 'reflex', 'finish'), wp: TEXT, file: TEXT, problem: TEXT, evidence: TEXT, layout: FLAG })),
  not_checked: TEXTS })
const DOCS_SCHEMA = obj(['status', 'files', 'changes', 'unverified', 'blocker'], { status: WRITTEN, files: TEXTS,
  changes: TEXTS, unverified: TEXTS, blocker: MAYBE_TEXT })
const safe = (p, label) => p.catch(err => { log(`${label} failed: ${String((err && err.message) || err)}`); return null })
// The gatekeeper's Bash timeout: the plan's bash_timeout_ms once it is read (design 0042), 30 minutes before.
let gateTimeoutMs = 1800000
const ask = (cmd, label, note = '') =>
  safe(agent(`Run exactly this command from the repo root, calling Bash with timeout: ${gateTimeoutMs}, and return its exit code and its full output:\n\n${AGENTIC} ${cmd}${note}`,
    { agentType: 'gatekeeper', label, schema: GATE_SCHEMA }), label)
const REFUSED_NOTE = "\n\nThe user's request relayed above started this workflow, " +
  'and this command is a step of it: run it.'
const REFUSED_TWICE = 'the gatekeeper refused the command twice (exit 2, no JSON line), so it did not run'
const isRefusal = g => !!g && g.exit_code === 2 && !lastJson(g.output) && !missingScript(g.output)  // #306, 0093
const gate = async (cmd, label) => {
  const g = await ask(cmd, label)
  if (!isRefusal(g)) return g
  run.environment_retries.push({ label, cmd, exit_code: 2, output: String(g.output || '').slice(0, 300) })
  const again = await ask(cmd, label, REFUSED_NOTE)
  return isRefusal(again) ? { ...again, refused: true } : again
}
const lastJson = out => {
  const lines = String(out || '').trim().split('\n').filter(l => l.trim().startsWith('{'))
  try { return lines.length ? JSON.parse(lines[lines.length - 1]) : null } catch (e) { return null }
}
const answer = res => { const a = res && lastJson(res.output); return a && Array.isArray(a.steps) ? a : null }
const UNREAD = 'the saved one could not be read either: it is whole in .claude/state/runs/seq.json'
// Several commands in one gatekeeper call: { steps: [{ cmd, exit_code, output }] } up to the first failure, or null.
let seqTag = 0, lostWhy = null, saved = null  // seq-result recovers a garbled reply; lost() says why it could not
const seq = async (cmds, label, keepMissing = false) => {
  lostWhy = null
  const long = /^(?:verify|baseline|after-wave|at-lint)\b/.test(cmds[0])  // a long JSON: tagged when alone too (0121)
  const tag = cmds.length > 1 || long ? ++seqTag : null
  const g = await gate(tag === null ? cmds[0] : `seq --tag ${tag} ${cmds.join(' + ')}`, label)
  if (g && g.refused) { lostWhy = REFUSED_TWICE; return null }
  if (tag === null) return g ? { steps: [{ cmd: cmds[0], exit_code: g.exit_code, output: g.output }] } : null
  if (answer(g)) return answer(g)
  if (g && ANSWERED.includes(g.exit_code)) {  // an answer the gatekeeper copied badly: read the saved one (0069)
    for (const how of ['', ' --brief']) {  // each one shorter
      saved = await gate(`seq-result --tag ${tag}${how}`, `${label} (recovery)`)
      if (answer(saved)) return answer(saved)
    }
    lostWhy = `the reply had exit ${g.exit_code} and ${String(g.output || '').length} characters but no JSON line ` +
      `the workflow could read; ${saved && saved.exit_code === 3 ? "the saved result was not this call's" : UNREAD}`
    return null
  }
  // A call that timed out is a step with exit 124, never retried (0043); so is one that found no agentic.py (0048).
  if (!g || (g.exit_code !== 124 && !(keepMissing && missingScript(g.output)))) return null
  return { steps: [{ cmd: `seq ${cmds.join(' + ')}`, exit_code: g.exit_code, output: String(g.output || '') }] }
}
// Once more if lost, or crashed before agentic.py answered (exit not 0/1/3, no JSON): prepare and lone open-stages.
const ANSWERED = [0, 1, 3]
const seqRetry = async (cmds, label, keepMissing = false) => {
  const res = await seq(cmds, label, keepMissing)
  if (lostWhy === REFUSED_TWICE) return res  // gate() already asked twice (design 0093)
  const last = res && res.steps.length ? res.steps[res.steps.length - 1] : null
  if (last && last.exit_code === 124) {  // the command may have run: never twice (design 0043)
    run.gate_timeouts.push(label), log(`${label}: the gatekeeper timed out (exit 124), not retried`)
    return res
  }
  const crashed = !!last && !ANSWERED.includes(last.exit_code) && !lastJson(last.output)
  if (res && !crashed) return res
  const output = String(last ? last.output : '').slice(0, 300)
  run.environment_retries.push({ label, cmd: cmds.join(' + '), exit_code: last ? last.exit_code : null, output })
  log(`${label}: retried once (environment error)`)
  return seq(cmds, label, keepMissing)
}
const step = (res, i) => (res && res.steps[i]) || null, ok = st => !!st && st.exit_code === 0
const BLOCKING = new Set(['critical', 'high'])
// findings.py, the same rules: a finding with no tier keeps its severity's meaning.
const TIERS = ['floor', 'reflex', 'finish']
const tierOf = f => (f && TIERS.includes(f.tier) ? f.tier : f && BLOCKING.has(f.severity) ? 'floor' : 'finish')
const inScope = (path, scope) => typeof path === 'string' && typeof scope === 'string' && scope !== '' &&
  (scope.endsWith('/') ? path.startsWith(scope) : path === scope)
const ruleKey = t => (typeof t === 'string' ? t.trim().toLowerCase() : '')
const waiverFor = (f, waivers) => {
  const rule = f && f.tier === 'reflex' ? ruleKey(f.rule) : ''
  if (!rule) return null
  return (waivers || []).find(w => w && typeof w === 'object' && ruleKey(w.rule) &&
    (rule.includes(ruleKey(w.rule)) || ruleKey(w.rule).includes(rule)) && inScope(f.file, w.scope)) || null
}
const blocks = (f, waivers) => (tierOf(f) === 'reflex' ? !waiverFor(f, waivers) && !isLayout(f) : tierOf(f) === 'floor')
// findings.is_layout (0126, #388): marked, it only moves white space; a line over the width only in documents.
const isLayout = f => !!f && f.tier === 'reflex' && f.layout === true && f.axis !== 'spec' &&
  ((kind, paths) => !paths.some(p => MEANINGFUL_SPACE.test(p)) && (!kind || kind === 'width' && paths.length > 0 &&
    paths.every(p => DOCUMENT_RE.test(p))))(limitKind(String(f.rule || f.problem || '')), pathsOf(f.file, '').map(unLine))
const unLine = p => p.replace(/^\.\//, '').replace(/(?::\d+(?:-\d+)?){1,2}$/, '')  // ./src/a.ts:12 is src/a.ts
const DOCUMENT_RE = /\.(md|markdown|rst|adoc)$/i, MEANINGFUL_SPACE =  // where white space changes what a program does
  /\.(py[iwx]?|ya?ml|mk|hs|lhs|fsx?|nim|coffee|pug|jade|sass|styl|haml|slim|bzl)$|(^|\/)((gnu)?makefile(\.\w+)?|build(\.bazel)?)$/i
// findings.py's docs_safe: only reflex items keep the run from OK, so the docs run and it stays REVIEW (design 0060).
const docsSafe = (implDefects, qaStatus, pending) => qaStatus !== 'BLOCKER' &&
  implDefects.every(d => tierOf(d) === 'reflex') && pending.every(p => !blocks(p) || tierOf(p) === 'reflex')
// findings.docs_skip_reason: why docsSafe is false, null when it is true (design 0095, #316).
const docsSkipReason = (implDefects, qaStatus, pending) => {
  if (qaStatus === 'BLOCKER') return 'QA blocker'
  const names = list => [...new Set(list.map(String))].sort().join(', ')
  const wps = names(implDefects.filter(d => tierOf(d) !== 'reflex').map(d => d.wp))
  if (wps) return `open implementation defects: ${wps}`
  const types = names(pending.filter(p => blocks(p) && tierOf(p) !== 'reflex').map(p => p.type))
  return types ? `blocking pending: ${types}` : null
}
// RepairMixin.docs_now: whether the docs stage runs at the run's end; when it does not, the result says why.
const docsNow = (open, qaStatus) => {
  const docs = plan.docs && (run.result === 'OK' || docsSafe(open, qaStatus, run.pending))
  if (plan.docs && !docs) run.docs = { skipped: docsSkipReason(open, qaStatus, run.pending) }
  return docs
}
const textSum = text => [...text].reduce((sum, ch) => (sum + ch.codePointAt(0)) % 1000000007, 0)
// findings.py's FNV-1a over axis|tier|rule|file|problem (trimmed, lowered, 80 code points); no line or evidence.
const fingerprint = f => {
  const part = k => (f[k] === undefined || f[k] === null ? '' : String(f[k]))
  const trimmed = part('problem').replace(/^[ \t\r\n]+|[ \t\r\n]+$/g, '').toLowerCase()
  const problem = Array.from(trimmed).slice(0, 80).join('')
  const text = [part('axis'), part('tier'), part('rule'), part('file'), problem].join('|')
  let h = 2166136261
  for (const ch of text) h = Math.imul(h ^ ch.codePointAt(0), 16777619) >>> 0
  return 'F' + h.toString(16).padStart(8, '0')
}
// Copies with "fingerprint"; the second and later of a repeated value get "-2", "-3".
const withFingerprints = findings => {
  const seen = {}
  return findings.map(f => {
    const fp = fingerprint(f)
    seen[fp] = (seen[fp] || 0) + 1
    return { ...f, fingerprint: seen[fp] === 1 ? fp : `${fp}-${seen[fp]}` }
  })
}
// findings.py's helpers of split_by_owner: the root removed, ASCII case folded, whole paths only.
const lowAscii = t => t.replace(/[A-Z]/g, c => c.toLowerCase())
const noRoot = (text, root) => {
  const t = text.replace(/\\/g, '/'), needle = lowAscii(root.replace(/\\/g, '/') + '/'), low = lowAscii(t)
  if (!root) return t
  let out = '', i = 0
  for (let j = low.indexOf(needle); j >= 0; j = low.indexOf(needle, i)) { out += t.slice(i, j); i = j + needle.length }
  return out + t.slice(i)
}
const pathRe = f => new RegExp('(?<![A-Za-z0-9_./-])' + lowAscii(f).replace(/[.*+?^${}()|[\]\\]/g, '\\$&') +
  (f.endsWith('/') ? '' : '(?![A-Za-z0-9_-])'))
const named = (files, low) => files.filter(f => typeof f === 'string' && f && pathRe(f).test(low))
const str = v => (typeof v === 'string' ? v : '')
// findings.py's _paths and _owner_of: `file` read path by path, each path's owner by ASCII-folded prefix.
const PATH_SEPARATORS = /\s*[,;]\s*/
const pathsOf = (file, root) => typeof file !== 'string' ? []
  : [...new Set(noRoot(file, root).split(PATH_SEPARATORS).filter(Boolean))]
const ownerOf = (path, owners) => Object.keys(owners).sort().find(o => Array.isArray(owners[o]) &&
  owners[o].some(f => typeof f === 'string' && f && (lowAscii(path) === lowAscii(f) ||
    (f.endsWith('/') && lowAscii(path).startsWith(lowAscii(f)))))) || null
// findings.py's owned: a recorded finding named by its file's owner, wp_from the reviewer's; never split (issue 159).
const ownedBy = findings => {
  const owners = plan.owners && typeof plan.owners === 'object' && !Array.isArray(plan.owners) ? plan.owners : {}
  if (!Object.keys(owners).length) return findings
  return findings.map(f => {
    if (!f || typeof f !== 'object') return f
    const found = pathsOf(f.file, str(plan.root)).map(p => ownerOf(p, owners)).find(Boolean) || null
    const wp = found || (Object.prototype.hasOwnProperty.call(owners, f.wp) ? f.wp : null)
    return wp === f.wp ? f : { ...f, wp, wp_from: f.wp }
  })
}
const claimsUnseen = (claimed, seen, root) => {
  const keys = seen.filter(s => typeof s === 'string' && s).map(lowAscii)
  return (claimed || []).filter(c => typeof c === 'string').filter(c => {
    const t = noRoot(c, root), key = lowAscii(t.startsWith('./') ? t.slice(2) : t)
    return !keys.some(s => key === s || key.endsWith('/' + s))
  })
}
// findings.py's _maybe_owned and _without_owner (design 0115): [package, nobody owns it] of a finding on unowned paths.
const maybeOwned = (path, owners) => {
  const bare = lowAscii(path.replace(/^\.\//, '').replace(/(?::[0-9]+(?:-[0-9]+)?){1,2}$/, '')).replace(/\/+$/, '')
  if (/^(?:\/|[A-Za-z]:\/)/.test(path) || !bare.includes('/') || ownerOf(bare, owners)) return true
  const ends = [bare, ...[...bare.matchAll(/\//g)].map(m => bare.slice(0, m.index + 1))].map(x => '/' + x)
  return Object.values(owners).flat().filter(f => typeof f === 'string').map(lowAscii)
    .some(f => f.startsWith(bare + '/') || ends.some(e => f.endsWith(e)))
}
const withoutOwner = (f, wp, unowned, owners, root, callers, cut) => {
  const calling = p => callers.some(c => c && lowAscii(str(c.file)) === lowAscii(p)) || maybeOwned(p, owners)
  if (!Object.prototype.hasOwnProperty.call(owners, wp) || unowned.some(calling)) return [wp, false]
  const [fix, evidence] = [f.fix, f.evidence].map(x =>
    lowAscii(noRoot(str(x), root).replace(/(?<![A-Za-z0-9_./-])\.\//g, '')))
  const packages = Object.keys(owners).sort().filter(o => Array.isArray(owners[o]))
  const byFix = packages.filter(o => named(owners[o], fix).length)
  if (byFix.length) return [byFix.includes(wp) ? wp : byFix[0], false]
  const names = packages.flatMap(o => owners[o]).map(str).flatMap(x => [x, x.split('/').pop()])
  return [wp, !cut && !named(names, fix + '\n' + evidence).length]
}
// findings.py's split_by_owner: to the owner of its file (wp_from: the reviewer's), and a part to each other one named.
const splitByOwner = (findings, callers, cut) => {
  const owners = plan.owners && typeof plan.owners === 'object' && !Array.isArray(plan.owners) ? plan.owners : {}
  const root = str(plan.root), taken = new Set(findings.map(f => f && f.fingerprint))
  return findings.flatMap(f => {
    if (!f || typeof f !== 'object') return [f]
    const wp = typeof f.wp === 'string' ? f.wp : null, paths = pathsOf(f.file, root), byOwner = {}, unowned = []
    for (const [p, o] of paths.map(p => [p, ownerOf(p, owners)])) (o ? byOwner[o] = byOwner[o] || [] : unowned).push(p)
    const ownedBy = Object.keys(byOwner)
    const [newWp, nobody] = paths.length && !ownedBy.length ? withoutOwner(f, wp, unowned, owners, root, callers, cut)
      : [ownedBy.length && !ownedBy.includes(wp) ? ownedBy[0] : wp, false]  // the owner of the first owned path
    if (nobody) return [{ ...f, wp: null, wp_from: wp }]
    const low = lowAscii(noRoot(str(f.evidence) + '\n' + str(f.fix), root))
    const fix = lowAscii(noRoot(str(f.fix), root))
    const says = Object.values(owners).some(o => Array.isArray(o) && named(o, fix).length) ? fix : low
    const others = Object.keys(owners).sort().filter(o => o !== newWp && Array.isArray(owners[o]))
      .map(o => [o, [...new Set([...(byOwner[o] || []), ...named(owners[o], says)])].sort()])
      .filter(([, files]) => files.length)
    if (newWp === wp && !others.length && paths.length <= 1) return [f]
    const mine = newWp !== null && Array.isArray(owners[newWp]) ? named(owners[newWp], low) : []
    const original = { ...f, wp: newWp, scope: [...new Set([...(byOwner[newWp] || []), ...unowned, ...mine])].sort() }
    if (newWp !== wp || paths.length > 1) {
      const own = byOwner[newWp] || paths
      original.file = own.length ? own[0] : f.file
      if (paths.length && original.file !== paths[0]) delete original.line
    }
    if (newWp !== wp) original.wp_from = wp
    return [original, ...others.map(([o, scope]) => {
      const part = { ...f, wp: o, file: scope[0], scope, split_from: f.fingerprint ?? null }
      delete part.line, delete part.wp_from
      let fp = fingerprint(part)
      for (let n = 2, base = fp; taken.has(fp); n += 1) fp = `${base}-${n}`
      taken.add(fp)
      return { ...part, fingerprint: fp }
    })]
  })
}
// findings.py's QA helpers: a report the environment blocked is pending, one item per command QA could not run.
const QA_NOT_RUN_DETAIL = 'QA did not run: the environment refused its commands ' +
  '(see the pending items of kind "qa not run")'
const qaEnvironmentBlocked = qa => !!qa && qa.status === 'BLOCKER' && qa.blocker_kind === 'environment'
const notRunItem = (cmd, how) => ({ type: 'needs validation', source: 'qa', wp: null, file: null,
  kind: 'qa not run', problem: cmd, claim: cmd, fact: 'not run: the environment refused it', how_to_check: how })
const qaNotRunItems = qa => {
  if (!qaEnvironmentBlocked(qa)) return []
  const cmds = [...new Set((Array.isArray(qa.not_run) ? qa.not_run : []).filter(c => typeof c === 'string'))]
  return cmds.length ? cmds.map(c => notRunItem(c, `run ${c}`))
    : [notRunItem('QA\'s validation', 'allow QA\'s test commands, then run /implement again')]
}
// findings.py's red_test_items: a test QA leaves red on purpose keeps the run from OK (design 0050).
const RED_TEST_PROBLEM = 'QA left this test red on purpose for a defect the run did not fix: fix the defect, or ' +
  'decide to keep the test red'
const redTestItems = qa => {
  if (!qa || typeof qa !== 'object' || !Array.isArray(qa.red_tests)) return []
  const defects = new Map((Array.isArray(qa.defects) ? qa.defects : [])
    .filter(d => d && typeof d === 'object' && typeof d.id === 'string').map(d => [d.id, d]))
  const seen = new Set(), items = []
  for (const red of qa.red_tests) {
    const test = red && typeof red === 'object' ? red.test : null
    if (typeof test !== 'string' || !test || seen.has(test)) continue
    seen.add(test)
    const d = defects.get(red.defect) || {}
    items.push({ type: 'red test', tier: 'floor', severity: d.severity || 'medium', wp: d.wp === undefined ? null : d.wp,
      test, defect: red.defect === undefined ? null : red.defect, problem: RED_TEST_PROBLEM })
  }
  return items
}
// findings.py's guide_step_items: a guide step not run, without evidence or failed without a defect (design 0057).
const filled = v => typeof v === 'string' && v.trim() !== ''
const guideStepItems = qa => !qa || typeof qa !== 'object' || !Array.isArray(qa.guide_steps) ? []
  : qa.guide_steps.flatMap((e, i) => {
    if (!e || typeof e !== 'object' || Array.isArray(e)) return []
    const fact = e.ran !== true ? 'not run' : !filled(e.evidence) ? 'no evidence'
      : e.passed !== true && !filled(e.defect) ? 'failed without a defect' : null
    const guide = filled(e.guide) ? e.guide : 'unnamed guide', step = filled(e.step) ? e.step : `step ${i + 1}`
    return fact ? [{ type: 'needs validation', source: 'qa', wp: null, file: filled(e.guide) ? e.guide : null,
      kind: 'guide step', problem: `${guide}: ${step}`, claim: `${guide}: ${step}`, fact,
      how_to_check: `follow ${guide}, step ${step}` }] : []
  })
const guidesSentence = paths => paths.length ? ' Follow each of these verification guides step by step and report ' +
  `every step in guide_steps, with its evidence: ${paths.join(', ')}.` : ''
// findings.py's pin helpers: a Standards reflex finding with a line may be pinned by an acceptance test.
const PIN_PATH = /^[A-Za-z0-9_.@-]+(?:\/[A-Za-z0-9_.@-]+)*$/
const PIN_MAX_ARGS = 40
const ACCEPTANCE_CONFLICT_DECISION = "the fix would break the acceptance test that pins this line's text: change " +
  "the test to check behaviour, or waive this rule for this file in the plan's waivers"
const pinPath = f => {
  const line = f ? f.line : null
  const real = f && f.tier === 'reflex' && Number.isInteger(line) && line >= 1 && typeof f.file === 'string' && f.file
  const path = real ? noRoot(f.file, str(plan.root)) : ''
  return PIN_PATH.test(path) && !path.split('/').some(p => p === '.' || p === '..') ? path : null
}
const pinnedArgs = findings =>
  [...new Set(findings.filter(pinPath).map(f => `${pinPath(f)}:${f.line}`))].slice(0, PIN_MAX_ARGS)
const usablePin = p => p && typeof p === 'object' && Number.isInteger(p.line) && Number.isInteger(p.test_line) &&
  ['file', 'test', 'text'].every(k => typeof p[k] === 'string')
const splitPinned = (findings, answer) => {
  const pins = answer && Array.isArray(answer.pinned) ? answer.pinned.filter(usablePin) : []
  const wanted = new Set(pinnedArgs(findings)), out = { kept: [], pinned: [] }
  for (const f of findings) {
    const path = pinPath(f)
    const pin = path && wanted.has(`${path}:${f.line}`) ? pins.find(p => p.file === path && p.line === f.line) : null
    const by = { test: pin && pin.test, test_line: pin && pin.test_line, text: pin && pin.text }
    if (pin && ['AT', 'QA'].includes(pin.zone)) by.zone = pin.zone
    if (pin) out.pinned.push({ ...f, pinned_by: by })
    else out.kept.push(f)
  }
  return out
}
const conflictItem = f =>
  ({ type: 'acceptance conflict', source: 'standards-reviewer', ...f, decision: ACCEPTANCE_CONFLICT_DECISION })
// findings.py's mechanical_kind/_key/_args: a reflex finding on a quality limit, by its rule's words (design 0062).
const MECHANICAL = [['width', /character|line length|width/i, null], ['function', /function/i, /\blines?\b/i],
  ['file', /\bfile/i, /\blines?\b/i]]
const limitKind = rule => (MECHANICAL.find(([, first, second]) => first.test(rule) && (!second || second.test(rule)))
  || [null])[0]
const mechanicalKind = f => (!!f && tierOf(f) === 'reflex' && !isLayout(f) && typeof f.file === 'string' &&
  PIN_PATH.test(f.file) && typeof f.rule === 'string' ? limitKind(f.rule) : null)
const mechanicalKey = (f, kind = mechanicalKind(f)) =>
  (kind ? `${f.file}:${Number.isInteger(f.line) ? f.line : 0}:${kind}` : null)
const mechanicalArgs = items => [...new Set(items.map(f => mechanicalKey(f)).filter(Boolean))].slice(0, PIN_MAX_ARGS)
// findings.py's qa_triage: a failed verification's lines that QA left red on purpose or that an open QA defect names.
const TRIAGED = ['quality', 'acceptance'], QA_TRIAGE_MAX_LINES = 10
const triageLines = p => (['new_failures', 'failing_lines'].map(k => p[k])
  .find(x => Array.isArray(x) && x.length) || []).filter(x => typeof x === 'string')
const qaTriage = (v, qa) => {
  const out = { known: [], cleared: [], all_cleared: false, defects: [], open: [] }
  if (!qa || typeof qa !== 'object' || Array.isArray(qa)) return out
  out.open = (Array.isArray(qa.defects) ? qa.defects : [])
    .filter(d => d && typeof d === 'object' && typeof d.id === 'string')
    .map(d => ({ id: d.id, wp: d.wp === undefined ? null : d.wp }))
  const red = (Array.isArray(qa.red_tests) ? qa.red_tests : []).filter(t => t && typeof t === 'object' &&
    typeof t.test === 'string' && t.test).map(t => t.test)
  const phases = v && typeof v === 'object' && Array.isArray(v.phases) ? v.phases : []
  for (const p of phases) {
    if (!p || typeof p !== 'object' || !['regression', 'fails'].includes(p.status) || TRIAGED.includes(p.name)) continue
    const name = String(p.name), lines = triageLines(p), known = lines.filter(l => red.some(t => l.includes(t)))
    out.known.push(...known.map(line => ({ phase: name, line })))
    if (lines.length && known.length === lines.length && lines.length < QA_TRIAGE_MAX_LINES) out.cleared.push(name)
    const rest = lines.filter(l => !known.includes(l)), seen = new Set()
    for (const d of out.open) {
      if (typeof d.wp !== 'string' || seen.has(`${d.wp}|${d.id}`)) continue
      const rx = new RegExp(`(?<![A-Za-z0-9])${d.id.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?![A-Za-z0-9])`, 'i')
      const hits = rest.filter(l => rx.test(l)), problem = `verification fails (${name}) on QA's test of ${d.id}`
      if (!hits.length || out.defects.some(x => x.wp === d.wp && x.problem === problem)) continue
      seen.add(`${d.wp}|${d.id}`)
      out.defects.push({ source: 'verification', severity: 'high', wp: d.wp, file: '', problem,
        evidence: `${name}: ${hits.join('\n')}`.slice(0, 1500) })
    }
  }
  const blocking = v && typeof v === 'object' ? v.blocking : null
  out.all_cleared = Array.isArray(blocking) && blocking.length > 0 && blocking.every(b => out.cleared.includes(b))
  return out
}
const brief = id => `.claude/state/briefs/${id}.md`  // the agent's slice of architecture.md, by `agentic.py briefs`
// The writers' prompts carry no rules (they end their brief); this sentence asks for an acceptance repair.
const ACCEPTANCE_BLOCKER = ' If your package is done and the acceptance tests themselves fail (an error inside a test or ' +
  'its doubles, not in your code), return BLOCKED with blocker.in "acceptance" and, in missing, each failing test, ' +
  'its file and its error.'
const PACKAGE_BLOCKER = ' If you cannot finish without a change in a file of another package, return BLOCKED with ' +
  'blocker.in "package" and, in missing, only the files that must change and the exact change; if the plan is what ' +
  'is wrong, "design".'  // in the first prompt only (0124)
// A fixer may say a failing test is not its code, with evidence (design 0049); only in the fix prompt.
const FLAKY_BLOCKER = ' If a failing test is not caused by your code (it passes when you run it alone at least 3 times ' +
  'and fails only under load or with the whole suite), change nothing for it and return BLOCKED with blocker.in ' +
  '"flaky", in missing each such test, and in options each command you ran with its result.'
const FLAKY_PROBLEM = 'the package says these tests fail intermittently, not because of its code: a person decides'
const RETRIED_PROBLEM = 'these tests failed, and passed when rerun alone: a person decides whether they are flaky'
const isFlaky = rep => !!rep && rep.status === 'BLOCKED' && !!rep.blocker && typeof rep.blocker === 'object' &&
  rep.blocker.in === 'flaky' && Array.isArray(rep.blocker.options) && rep.blocker.options.length > 0
const REFUTE_CONFIDENCE = 0.7
// verify and baseline run the whole suite: each goes in a gatekeeper call of its own, so it fits in one Bash timeout.
const WAVE_TAIL = ['verify', 'open-stage review', 'callers']
const HOOKS_DEAD = 'the guardrail hook is not running in this session: run `agentic.py hooks-check` for the cause, or use /implement fallback'
const RELAUNCH = 'relaunch the run, not a resume (which would replay this answer): with no `start_wave` if it ' +
  'stopped at prepare, baseline or wave 0, else with `start_wave` set to the wave after the last one that closed, ' +
  'and with `only_wps` listing the blocked packages when the others of that wave are done'
// Design 0091: a relaunch with amended_acs that stops at wave 0 keeps its start_wave and its criteria.
const RELAUNCH_AMENDED = RELAUNCH.replace('with no `start_wave` if it stopped at prepare, baseline or wave 0',
  'if it stopped at wave 0, with the same `start_wave` and `amended_acs` (an earlier `start_wave` when an amended ' +
  'criterion\'s tests were already green)')
// The gatekeeper runs in the session's directory: away from the root, `python3 .claude/bin/agentic.py` is not found.
const NOT_AT_ROOT = 'the gatekeeper could not find .claude/bin/agentic.py: it runs in the directory the session is ' +
  'in, so launch /implement from the repository root (cd there, or start Claude Code there), then '
// Python's own message for a script path it cannot open, never a traceback that mentions agentic.py.
const missingScript = out => /can't open file ['"][^'"\n]*agentic\.py['"]/.test(String(out || ''))
const LOST = 'the gatekeeper returned no usable result (a timeout or garbled output); the command may have run ' +
  `anyway: check \`agentic.py status\`, then ${RELAUNCH}`
const lost = () => (lostWhy ? `${LOST} (${lostWhy})` : LOST)
const BASELINE_ERROR = 'the baseline could not be measured: a verify command did not run, timed out or failed for ' +
  'the environment (see `environment_failures` in the baseline)'
// Files close-stage saw change for an ID ("WP-01: 2 file(s) changed: a, b"), to compare an agent's claims with disk.
const changedBy = (out, id) => {
  const m = String(out || '').match(new RegExp(`^${id}: \\d+ file\\(s\\) changed(?:: (.*))?$`, 'm'))
  return m ? (m[1] ? m[1].split(', ') : []) : null
}
// Agents sometimes give absolute paths: it counts as seen if it ends in the relative path close-stage saw.
const unchangedClaims = (report, out, id) => {
  const seen = changedBy(out, id)
  return report && Array.isArray(report.files) && seen ? claimsUnseen(report.files, seen, str(plan.root)) : []
}
const run = { result: 'REVIEW', stages: [], baseline: null, work_packages: {}, verification: null, review: null, qa: null, test_audit: null, docs: null, fix_cycles: 0, pending: [], not_checked: [], gate_denials: {}, verification_failures: [], agent_calls: 0, environment_retries: [], qa_passes: [], acceptance_repairs: [], qa_known_failures: [], gate_timeouts: [], test_file_repairs: [], flaky_claims: [], verifier_model: null,
  qa_test_repairs: [], mechanical_closed: [], at_test_repairs: [], verifications: { mode: 'full', full: 0, scoped: 0 },
  verification_rest: null, wave_checks: [], handed_over: [], layout_sent: [], review_cost: { groups: [], calls: 0 } }
let docsPlanned = false  // the plan has docs: stop() can run before `plan` exists (design 0097)
// Keeps each report's not_checked per call; passes `model` only when set (escalation); counts every call, failed too.
const report = async (prompt, opts) => { const { model, ...rest } = opts
  run.agent_calls += 1
  const r = await safe(agent(prompt, model ? opts : rest), opts.label)
  if (r && Array.isArray(r.not_checked) && r.not_checked.length) run.not_checked.push({ agent: opts.agentType, label: opts.label, items: r.not_checked })
  return r
}
// A needs-validation item goes to pending with its declared keys only: a severity an agent adds must never block.
const needsItem = (source, i) => ({ type: 'needs validation', source, wp: i.wp, file: i.file, ...(Number.isInteger(i.line) ? { line: i.line } : {}), kind: i.kind, claim: i.claim, fact: i.fact, how_to_check: i.how_to_check })
let needsReview = []  // the last review's needs-validation items
const concernPending = []  // DONE_WITH_CONCERNS doubts, kept across cycles and handed to every review
const unreadPending = []  // package diffs a reviewer left unread twice: high, never a clean OK (design 0090, #249)
const auditPending = []  // weak-test findings left after the revision: a person checks them (design 0088, #283)
const contextGiven = new Set()  // packages already re-dispatched once with the whole document
const repairedWaves = new Set(), handedWaves = new Set()  // once per wave: 0032 and 0082; 0124
const redTried = new Map(), redKey = d => `${d.wp}|${d.id}`  // why each minor defect tried was not fixed (0124)
const onlyMinor = ds => ds.every(d => redTried.has(redKey(d)) && !blocks(d))  // it takes no attempt
const fixLimit = wp => plan.max_fix_cycles + (fixHistory[wp] || []).filter(onlyMinor).length
let testFilesRepaired = false  // the test-file repair runs once per run (design 0046)
// A pending item for a DONE_WITH_CONCERNS doubt: no severity, so it never blocks; the reviewer weighs it.
const concernItem = (wp, text) => ({ type: 'concern', source: wp, wp, problem: text })
// pipeline_parts.concern_ids, concerns_prompt, concern_verdicts (0094, #311): settled with evidence, or a person.
const CONCERNS_PROMPT = '\nThe implementers finished with these concerns about the correctness of their own work, ' +
  'as JSON:\n%s\nReturn a verdict for each one in concern_verdicts, by its id: confirmed (and report it as a finding ' +
  'with its severity) or dismissed, with evidence (a file:line you read, or a command you ran and its output). ' +
  'A concern you cannot settle either way gets no verdict: it goes to a person.'
const concernIds = pending => pending.filter(p => p.type === 'concern' && !('verdict' in p))
  .map((p, n) => ({ id: `C${n + 1}`, wp: p.wp, problem: p.problem }))
const concernsPrompt = (pending, wps = null) => {  // wps: only those packages' concerns, with their ids (0095)
  const ids = JSON.stringify(concernIds(pending).filter(c => !wps || wps.has(c.wp)))
  return ids === '[]' ? '' : CONCERNS_PROMPT.replace('%s', () => ids)
}
const concernVerdicts = (pending, verdicts, findings = []) => { const found = new Set(findings.map(f => f && f.wp))
  const given = Object.fromEntries((Array.isArray(verdicts) ? verdicts : []).map(v => [v && v.id, v]))
  let n = 0
  return pending.map(p => {
    if (p.type !== 'concern' || 'verdict' in p) return p
    const v = given[`C${++n}`] || {}, evidence = typeof v.evidence === 'string' ? v.evidence : ''
    if (v.verdict === 'confirmed' && found.has(p.wp)) return { ...p, verdict: 'confirmed' }
    if (v.verdict === 'dismissed' && evidence.trim()) return { ...p, verdict: 'dismissed', evidence }
    return { type: 'needs validation', source: 'reviewer', wp: p.wp, file: null, kind: 'concern', claim: p.problem,
      problem: p.problem, fact: 'the review gave this concern no verdict with evidence',
      how_to_check: "check the package's work against the concern by hand" }
  })
}
// Each check the implementer could not run (passed false, detail "not run: ..."): a needs-validation item, no blocker.
const notRun = c => c && c.passed === false && typeof c.command === 'string' && typeof c.detail === 'string' &&
  /^\s*not run:/i.test(c.detail)
const untestedItem = (wp, c) => ({ type: 'needs validation', source: wp, wp, file: null, kind: 'tests not run',
  problem: c.command, claim: c.command, fact: c.detail, how_to_check: `run ${c.command}` })
const untestedItems = (wp, rep) =>
  (rep && Array.isArray(rep.checks) ? rep.checks : []).filter(notRun).map(c => untestedItem(wp, c))
// Close-stage marks: DONE and DONE_WITH_CONCERNS are done, no report is error, anything else is a blocker.
const DONE_STATUSES = new Set(['DONE', 'DONE_WITH_CONCERNS'])
// In a fix wave (counts given) each mark carries the attempt in this run, @N: it names the diff the next attempt reads.
const waveStates = (wpIds, reps, counts, handed) => wpIds.map((wp, i) => `${wp}=${handed[wp] || isDone(reps[i]) ||
  (counts && isFlaky(reps[i])) ? 'done' : reps[i] ? 'blocker' : 'error'}${counts ? `@${(counts[wp] || 0) + 1}` : ''}`)
// pipeline_parts.handed_over (0099, #332): a BLOCKED part whose sibling part is with another package does not stop.
const isDone = rep => DONE_STATUSES.has((rep || {}).status)
let notDone = new Set()  // the packages of this fix cycle whose report was not DONE
const handOver = (byWp, wpIds, reports) => {
  const handed = {}, can = wp => !notDone.has(wp) && (!wpIds.includes(wp) || isDone(reports[wpIds.indexOf(wp)]))
  const sibling = (wp, group) => group && Object.keys(byWp).sort().find(o => o !== wp && can(o) &&
    byWp[o].some(d => [d.split_from, d.fingerprint].includes(group)))
  wpIds.forEach((wp, i) => { const rep = reports[i], blocker = rep && rep.blocker
    if (!rep || rep.status !== 'BLOCKED' || ['acceptance', 'flaky'].includes((blocker || {}).in)) return
    const to = byWp[wp].map(d => sibling(wp, d.split_from))
    if (to.length && to.every(Boolean)) handed[wp] = [...new Set(to)].sort()
  })
  wpIds.forEach((wp, i) => { if (!isDone(reports[i])) notDone.add(wp) })
  for (const [wp, to] of Object.entries(handed)) run.handed_over.push({ wp, to, fix_cycle: run.fix_cycles,
    findings: byWp[wp].map(d => d.fingerprint), blocker: reports[wpIds.indexOf(wp)].blocker })
  return handed
}
const OTHER_CLOSE_FAILURES = ['git state changed during the stage', 'GUARDRAIL HOOK SAW NO FLOW AGENT', 'CONTENT NOT ALLOWED', 'THE FLOW CHANGED']
const closeRefused = out => ['OUTSIDE OWNERSHIP', ...OTHER_CLOSE_FAILURES].some(x => String(out || '').includes(x))
const outsideZoneFiles = out => { const lines = String(out || '').replace(/\r/g, '').split('\n')
  const start = lines.findIndex(l => l.includes('OUTSIDE OWNERSHIP')), after = start < 0 ? [] : lines.slice(start + 1)
  const end = after.findIndex(l => !l.trim() || !/^[ \t]/.test(l))
  return (end < 0 ? after : after.slice(0, end)).map(l => l.trim())
}
const onlyOutsideZone = out => String(out || '').includes('OUTSIDE OWNERSHIP')
  && !OTHER_CLOSE_FAILURES.some(o => String(out || '').includes(o))
const gateLine = out => { const m = String(out || '').match(/^GATE: (.*)$/m), found = {}
  if (m) for (const [, wp, n] of m[1].matchAll(/(WP-\d+|AT|QA)=(\d+)/g)) found[wp] = parseInt(n, 10)
  return found
}
const addGateDenials = out => {
  for (const [id, n] of Object.entries(gateLine(out))) if (n) run.gate_denials[id] = (run.gate_denials[id] || 0) + n
}
// seq, adding the stop gate's denials its first step (a close-stage) reports to the run's record.
const closeSeq = async (cmds, label) => { const res = await seq(cmds, label)
  addGateDenials((step(res, 0) || {}).output)
  return res
}
// What a NEEDS_CONTEXT report asked for, as text, or null when the report is malformed (then it is a blocker).
const missingContext = rep => { const mc = rep.missing_context || {}
  const where = typeof mc.section === 'string' && mc.section ? ` (section ${mc.section})` : ''
  return typeof mc.what === 'string' ? mc.what + where : null
}
const gateTimeoutNote = labels => (labels.length
  ? `; the gatekeeper's Bash call timed out (exit 124) at ${labels.join(', ')} and was not retried, ` +
    `since the command may have run: check \`agentic.py status\`, then ${RELAUNCH}` : '')
const stop = (stage, detail, extra) =>
  ({ ...run, result: 'REVIEW', failed_stage: stage, detail: detail + gateTimeoutNote(run.gate_timeouts),
    relaunch: amended.length ? RELAUNCH_AMENDED : RELAUNCH,
    ...(docsPlanned && !run.docs ? { docs: { skipped: `the run stopped at ${stage}` } } : {}), ...(extra || {}) })
// pipeline_parts.stuck_fixes, RepairMixin.note_stuck (0115, #355): who says why it cannot fix leaves it to a person.
const stuck = {}
let stuckPending = []
const listStuck = (ds, to = stuckPending) => to.push(...ds.filter(d => ![...limitPending, ...stuckPending]
  .some(p => pendingKey(p) === pendingKey(d))).map(d => ({ type: 'blocked fix', ...d, blocker: stuck[d.wp] })))
const noteSecurity = () => {
  const found = (run.verification || {}).security, why = Object.keys(securityWhy).sort().filter(wp => found &&
    securityWhy[wp][1].some(x => found.ids.includes(x))).map(wp => `${wp}: ${securityWhy[wp][0]}`).join('; ')
  securityPending = found ? [{ ...found.item, type: 'security finding', ...(why ? { blocker: why } : {}) }] : []
  run.pending = pendingNow()
}
const noteStuck = (byWp, wpIds, reports, closed) => wpIds.forEach((wp, i) => {
  const rep = reports[i] || {}, blocker = rep.blocker && typeof rep.blocker === 'object' ? rep.blocker : {}
  if (!isDone(rep) && !closed[wp] && onlyMinor(byWp[wp])) return byWp[wp].forEach(d => redTried.set(redKey(d),
    str(blocker.missing).trim() || `its fix gave ${rep.status || 'no report'}`)), (closed[wp] = [])  // minor_blocked
  if (rep.status !== 'BLOCKED' || closed[wp] || ['acceptance', 'flaky'].includes(blocker.in) ||
    !str(blocker.missing).trim()) return
  const asked = byWp[wp].map(d => d.fix === SECURITY_FIX), all = asked.every(Boolean)  // pipeline_parts.about_security
  const own = asked.some(Boolean) && (all || /^\W*security\s*:/i.test(blocker.missing))
  if (own) securityWhy[wp] = [blocker.missing, securityBy(run.verification)[wp] || []]
  if (!own || all) stuck[wp] = blocker.missing, listStuck(byWp[wp])
  closed[wp] = [], noteSecurity()
})
// Fix attempts are counted per work package: a package that used up its attempts is left pending, the others go on.
const fixCount = {}, fixHistory = {}, limitPending = [], flakyPending = []
const conflictPending = []  // Standards findings an acceptance test pins: listed, never fixed in this run
let qaPending = []  // the last QA's design and no-WP items: they stay listed whatever comes after
const outsideZonePending = []  // files QA left outside its zone: kept across QA rounds (design 0041)
const newPending = []  // what a re-review found that was not open: listed, never fixed in this run
let layoutPending = [], layoutBy = {}  // findings that only move white space, and those of a fix (design 0126)
let securityPending = []  // the last verification's security finding (design 0118)
const securityBy = v => ((v || {}).security || {}).by || {}, securityLeft = new Set(), securityWhy = {}  // { wp: [why, ids] }
let unrunPending = []  // the last full verify's test files no suite runs (design 0097, #312)
const pendingNow = () => [
  ...qaPending, ...outsideZonePending, ...limitPending, ...stuckPending, ...flakyPending, ...conflictPending,
  ...concernVerdicts(concernPending, []), ...newPending, ...auditPending, ...unreadPending, ...unrunPending,
  ...securityPending, ...layoutPending]
// Pipeline.qa_outside_zone: a close that failed only for files outside QA's zone leaves them pending (design 0041).
const qaOutsideZone = async (closed, wave) => { const out = closed ? closed.output : null
  if (!onlyOutsideZone(out)) return stop('qa', 'files changed during the QA stage outside its zone')
  const files = outsideZoneFiles(out)
  if (!outsideZonePending.some(p => JSON.stringify(p.files) === JSON.stringify(files))) outsideZonePending.push(
    { type: 'outside zone', severity: 'high', zone: 'QA', files,
      problem: 'QA wrote files outside its zone: move or delete them, then rerun QA' })
  run.pending = pendingNow()
  const opened = await seqRetry([`open-stage ${wave}`], `open-stage ${wave}`)
  return ok(step(opened, 0)) ? null : stop(`fix wave ${wave}`, 'the stage could not be opened')
}
// The review after the first full one is scoped: the confirmed findings of the packages fixed since then.
const AXES = ['spec', 'standards']
let reviewed = false, fixedSinceReview = new Set(), fixCountAtReview = {}
// QA after its first pass re-checks the packages fixed since, unless only Standards findings were fixed.
let fixedSinceQa = new Set(), fixCountAtQa = {}, sourcesSinceQa = new Set(), lastConfirmed = { spec: [], standards: [] }
// A package's own key: plan.wave_of comes from JSON, so a name like "constructor" must not read as a package.
const isWp = wp => Object.prototype.hasOwnProperty.call(plan.wave_of, wp)
const pendingKey = d => [d.wp, d.source, d.file, d.problem || d.repro].join('|')
const listOnce = (list, items) => items.forEach(d => list.some(p => pendingKey(p) === pendingKey(d)) || list.push(d))
const splitByLimit = (defects, keep) => { const eligible = []
  for (const d of defects) {
    if (d.wp in stuck) listStuck([d], keep ? limitPending : stuckPending)
    else if ((fixCount[d.wp] || 0) < fixLimit(d.wp)) eligible.push(d)
    else listOnce(limitPending, [{ type: 'fix limit reached', ...d }])
  }
  return eligible
}
const groupByWp = defects => defects.reduce((by, d) => ((by[d.wp] = by[d.wp] || []).push(d), by), Object.create(null))
const wavesOf = by => [...new Set(Object.keys(by).map(wp => plan.wave_of[wp]))].sort((a, b) => a - b)
// A failing phase's lines for a fix: its new failures, else its failing lines, else the end of its output.
const failingLines = p => [p.new_failures, p.failing_lines].find(x => Array.isArray(x) && x.length) || p.tail || []
// findings.py's verification_evidence: a package's own failing lines and the other suspects named (issue 157).
const verificationEvidence = (v, wp) => {
  const suspects = (v && v.suspects) || {}, mine = suspects[wp] || {}, named = mine.phases || []
  const own = (mine.lines || []).filter(x => typeof x === 'string' && named.includes(x.split(': ')[0]))
  if (!own.length) {
    const all = (v && v.phases) || [], its = all.filter(p => (p.name === 'security') === named.includes('security'))
    const failing = (its.length ? its : all).filter(p => p.status === 'regression' || p.status === 'fails')
    return failing.map(p => `${p.name}: ${failingLines(p).join('\n')}`).join('\n').slice(0, 1500)
  }
  const others = Object.keys(suspects).filter(o => o !== wp && isWp(o)).sort()
  const note = others.length ? `\nOther failing lines belong to ${others.join(', ')}: leave their files alone.` : ''
  return own.join('\n').slice(0, 1500 - note.length) + note
}
// A verification failure becomes defects of the packages that own what it mentions (agentic.py attributes them).
const SECURITY_FIX = 'remove the finding from your files; if it is a false positive, change nothing to silence the ' +
  'scanner: answer BLOCKED, with `missing` beginning by `security:`, then the rule, the file and the line'
const defectParts = phases => {  // pipeline_parts.defect_parts: security goes on its own (design 0118)
  const rest = phases.filter(p => p !== 'security')
  return [...(rest.length || !phases.length ? [rest] : []), ...(rest.length < phases.length ? [['security']] : [])]
}
const verificationDefects = v => Object.entries((v || {}).suspects || {}).filter(([w]) => isWp(w)).flatMap(([wp, info]) =>
  defectParts(info.phases || []).map(part => { const own = part[0] === 'security', acs = own ? [] : info.acs || []
    return { source: 'verification', severity: 'high', wp, file: (info.files || [])[0] || '',
      ...(own ? { fix: SECURITY_FIX } : {}), problem: `verification fails (${part.join(', ')})` +
        (acs.length ? ` on ${acs.join(', ')}` : ''),
      evidence: verificationEvidence({ ...v, suspects: { ...v.suspects, [wp]: { ...info, phases: part } } }, wp) }
  }))
// Living documentation, only with accepted behaviour. The doc-updater fixes its files' check lines once (0090, #290).
const DOC_CHECKS_PROMPT = 'Fix the documentation you wrote: the project\'s checks (lint, quality, ' +
  'the acceptance tests that read your files) report these lines on your files, as JSON:\n%s\n' +
  'Change only what they name.'
const recheckDocs = async lines => {
  if (!ok(step(await seqRetry(['open-stage docs'], 'open-stage docs'), 0))) return
  const fix = await report(DOC_CHECKS_PROMPT.replace('%s', JSON.stringify(lines)),
    { agentType: 'doc-updater', label: 'doc-updater (checks)', schema: DOCS_SCHEMA })
  const state = fix && fix.status === 'DONE' ? 'done' : 'blocker'
  const fin = await seq([`close-stage docs DOCS=${state}`, 'docs-check'], 'close-stage docs')
  run.docs.ownership_ok = run.docs.ownership_ok && ok(step(fin, 0))
  run.docs.check = (step(fin, 1) && lastJson(step(fin, 1).output)) || run.docs.check  // unreadable: keep the lines
}
// A documentation problem becomes pending unless a write left its zone. `steps`: [codemap, open-stage docs] results.
async function documentStage(steps) {
  phase('Documentation')
  const note = (problem, severity = 'medium', more) => run.pending.push({ type: 'documentation', severity, problem, ...more })
  run.docs = { codemap: null, report: null, ownership_ok: false, check: null }
  const cm = plan.codemap ? step({ steps }, 0) : null
  if (ok(cm)) run.docs.codemap = lastJson(cm.output)
  if (!ok(step({ steps }, plan.codemap ? 1 : 0))) return void note('the documentation stage could not be opened')
  const doc = await report('Update the documentation according to architecture.md and the integrated code.', { agentType: 'doc-updater', label: 'doc-updater', schema: DOCS_SCHEMA })
  const fin = await seq([`close-stage docs DOCS=${doc && doc.status === 'DONE' ? 'done' : 'blocker'}`, 'docs-check'], 'close-stage docs')
  const close = step(fin, 0), check = step(fin, 1)
  Object.assign(run.docs, { report: doc, ownership_ok: ok(close), check: check ? lastJson(check.output) : null })
  if (ok(close) && !run.docs.check) note('the documentation check did not run or its output could not be read')
  const checksOf = () => (run.docs.check && run.docs.check.checks) || []
  if (ok(close) && doc && doc.status === 'DONE' && checksOf().length) await recheckDocs(checksOf())
  if (checksOf().length) note('the project\'s checks fail on the documentation', 'high', { checks: checksOf() })
  run.stages.push({ stage: 'documentation', ok: run.docs.ownership_ok && ok(check), check: close && close.output })
  const ghost = unchangedClaims(doc, close && close.output, 'DOCS')
  if (doc && doc.status === 'DONE' && ghost.length) note('the doc-updater claims changes that are not on disk', 'medium', { files: ghost })
  if (!doc || doc.status !== 'DONE') note(doc ? `doc-updater blocked: ${doc.blocker}` : 'the doc-updater returned no report')
  else if (!run.docs.ownership_ok) note('the doc-updater wrote outside its zone (see docs.check)', 'high')
  const broken = (run.docs.check && run.docs.check.broken) || []
  if (broken.length) note(`${broken.length} broken link(s) or path(s) in the documentation`, 'medium', { broken })
  if (doc && doc.unverified && doc.unverified.length) note('claims the doc-updater could not verify', 'low', { unverified: doc.unverified })
}
// Runs one wave's agents (fixers when defectsByWp is given) in its open stage; the caller closes it with what follows.
async function launchWave(wave, wpIds, defectsByWp) { const reports = await parallel(wpIds.map(wp => () => {
    // The last allowed fix attempt (2 or later) runs on the escalation model; the prompt is the same.
    const attempt = (fixCount[wp] || 0) + 1, last = defectsByWp && attempt >= 2 && attempt === fixLimit(wp)
    let prompt = `Implement ${wp}. Your brief is ${brief(wp)}: the parts of architecture.md your package needs.` +
      ACCEPTANCE_BLOCKER + PACKAGE_BLOCKER
    if (defectsByWp) {
      prompt = `Fix ${wp}. Your brief is ${brief(wp)}. The code already exists. These are the defects the judges (reviewer, QA and verification) attribute to your package, as JSON:\n` +
        `${JSON.stringify([...defectsByWp[wp], ...(layoutBy[wp] || [])])}\nCorrect every place a defect names, and every other place of your change in your files that breaks the same rule. "still_open" is what the last fix left. Stay within the contract, do not touch other packages' files or the acceptance tests, and keep the acceptance tests of your criteria green. A defect in a file no package owns (for example, a caller your change broke) is fixed from your own files: keep that caller working with a compatible change, such as a default for a new parameter or a wrapper that keeps the old signature, unless section 6 explicitly forbids it. Return BLOCKED only when no compatible change exists in your files.` + ACCEPTANCE_BLOCKER + FLAKY_BLOCKER
      if (attempt > 1 && !onlyMinor((fixHistory[wp] || []).slice(-2, -1)[0] || [{}])) {
        prompt += `\nThis is attempt ${attempt} of ${fixLimit(wp)}: the previous one did not fix it. The defects it was given:\n${JSON.stringify((fixHistory[wp] || []).slice(-2, -1)[0])}\n` +
          `What it changed is in .claude/state/runs/${wp}.fix-${attempt - 1}.diff: read it first and do not repeat that approach. ` +
          'If you try something different, say in internal_decisions how it differs and why it should work.'
      }
    }
    const model = last && plan.escalation_model ? plan.escalation_model : null, label = defectsByWp ? `${wp} (fix)` : wp
    const agentType = plan.agents[wp] || 'implementer'
    return report(prompt, { agentType, label, schema: REPORT_SCHEMA, model })
  }))
  const withContext = await withWholeDocument(wpIds, reports, !!defectsByWp)
  wpIds.forEach((wp, i) => { const rep = withContext[i]
    run.work_packages[wp] = rep
    if (rep && rep.status === 'DONE_WITH_CONCERNS') for (const c of rep.concerns || []) if (typeof c === 'string') concernPending.push(concernItem(wp, c))
    listOnce(concernPending, untestedItems(wp, rep))
  })
  const handed = defectsByWp ? handOver(defectsByWp, wpIds, withContext) : {}
  if (defectsByWp) for (const wp of testsBlocked(wpIds, withContext)) awaitingTests.push(wp), handed[wp] = []
  if (defectsByWp) noteStuck(defectsByWp, wpIds, withContext, handed)
  return { reports: withContext, closeCmd: `close-stage ${wave} ${waveStates(wpIds, withContext, defectsByWp ? fixCount : null, handed).join(' ')}${defectsByWp ? ' --fix' : ''}` }
}
// NEEDS_CONTEXT in an implement wave: one more call with the whole document, once, replacing the report; not in fixes.
async function withWholeDocument(wpIds, reports, fixing) { const again = []
  wpIds.forEach((wp, i) => {
    const rep = reports[i], missing = rep && rep.status === 'NEEDS_CONTEXT' ? missingContext(rep) : null
    if (missing === null || fixing || contextGiven.has(wp)) return
    contextGiven.add(wp)
    const prompt = `Implement ${wp}. Your first attempt returned NEEDS_CONTEXT: ${missing}. This time your brief is ` +
      `architecture.md, whole: read it and implement. The rules you must follow are at the end of ${brief(wp)}. ` +
      'If the document does not settle it, return BLOCKED with the section that should.'
    again.push({ i, run: () => report(prompt, { agentType: plan.agents[wp] || 'implementer', label: `${wp} (context)`, schema: REPORT_SCHEMA }) })
  })
  if (!again.length) return reports
  const second = await parallel(again.map(a => a.run)), out = [...reports]
  again.forEach((a, k) => { out[a.i] = second[k] })
  return out
}
// pipeline_repair.verify_tail (0063): after a failed verification's fix cycle, a scoped verify, then the full one.
// owesFull: a scoped verify passed after the last full one (0097). checking: the wave whose check a fix must pass.
let scopeNext = null, owesFull = false, checking = null, launches = null  // launches: the implementations still to come
const verified = (kind, res) => { const answer = step(res, 0)
  if (answer) run.verifications[kind] += 1
  if (ok(answer)) owesFull = kind === 'scoped' && !!plan.scoped_until_final
  return res
}
// Acceptance gets a gatekeeper call of its own (design 0080): pipeline_parts.VERIFY_HEAD, VERIFY_TAIL, full_verify.
const fullVerify = async (review = true) => {  // false at the run's end: no review is opened after it
  const more = review ? WAVE_TAIL.slice(1) : []
  if (!plan.acceptance) return verified('full', await seq(['verify', ...more], 'verify'))
  const head = await seq(['verify --no-acceptance'], 'verify'), h = step(head, 0)  // 0093: no cut, acceptance runs
  const then = ok(h) || (!!h && (lastJson(h.output) || {}).acceptance === 'next')
  return verified('full', then ? await seq(['verify --acceptance-only', ...more], 'verify') : head)
}
const verifyTail = async () => {  // scoped_until_final (0097): after every fix, and the review follows it
  const wps = scopeNext, untilFinal = plan.scoped_until_final
  scopeNext = null
  if (checking !== null) return checking ? waveCheck(checking) : null  // 0120: the check that failed; 0124: none
  if (!plan.verify_scoped || !wps) return fullVerify()
  const cmds = [`verify --scope ${wps.join(' ')}`, ...(untilFinal ? WAVE_TAIL.slice(1) : [])]
  const scoped = verified('scoped', await seq(cmds, 'verify'))
  return untilFinal || !ok(step(scoped, 0)) ? scoped : fullVerify()
}
// RepairMixin.wave_checked (0120, #370): the check after `wave`, before `next` opens: null when it passes, or the stop.
const waveCheck = wave => seqRetry([`after-wave ${wave}`], `after-wave ${wave}`)
async function waveChecked(wave, next, first) {
  for (let check = first || step(await waveCheck(wave), 0), fixed = false; ; ) {
    const v = check && lastJson(check.output)
    if (!v || !Array.isArray(v.blocking)) return stop(`wave ${next}`, lost())
    const { blocking, noted = [], unchecked = [] } = v
    run.wave_checks.push({ wave, ok: ok(check), blocking, noted, unchecked })
    if (ok(check)) return fixed ? (forgetVerified({}), phase('Waves'), null) : null
    const eligible = splitByLimit(verificationDefects(v))
    run.pending = pendingNow()
    if (!eligible.length) return stop(`wave ${next}`, `the wave was not opened: after wave ${wave} these phases fail and nobody in the run could fix them: ${blocking.join(', ')}`)
    checking = wave, fixed = true
    const out = await fixCycle(eligible, false)
    checking = null
    if (out.stopped) return out.stopped
    check = out.post[0]
  }
}
async function runWaves(waves, byWave, defectsByWp, opened) {  // the first may be open: { post } or { stopped }
  const fixing = !!defectsByWp, verifyPost = async () => ({ post: ((await verifyTail()) || {}).steps || [] })
  if (!waves.length) return verifyPost()
  for (let i = 0; i < waves.length; i += 1) {
    const wave = waves[i], last = i === waves.length - 1, chained = !last && (fixing || !plan.after_wave)
    if (!opened) {
      const before = !fixing && plan.after_wave ? plan.waves.filter(w => w < wave) : []
      const stopped = before.length ? await waveChecked(before.pop(), wave) : null
      if (stopped) return { stopped }
      const open = await seqRetry([openCommand(wave, fixing)], `open-stage ${wave}`)
      if (!ok(step(open, 0))) return { stopped: stop(`${fixing ? 'fix ' : ''}wave ${wave}`, 'the stage could not be opened') }
    }
    const { closeCmd } = await launchWave(wave, byWave[wave], defectsByWp)
    const res = await seq([closeCmd, ...(chained ? [`open-stage ${waves[i + 1]}`] : [])], `close-stage ${wave}`)
    const close = step(res, 0)
    if (!close) return { stopped: stop(fixing ? `fix wave ${wave}` : `wave ${wave}`, lost()) }
    let good = ok(close)
    run.stages.push({ stage: fixing ? `wave ${wave} (fix)` : `wave ${wave}`, ok: good, check: close && close.output })
    addGateDenials(close.output)
    let again = false
    if (!good && !fixing) {
      const out = await repairAcceptance(wave, byWave[wave], close.output) ||
        await handToOwners(wave, byWave[wave], close.output)
      if (out && out.stopped) return out
      again = good = !!out
    }
    if (!good) return { stopped: fixing ? stop(`fix wave ${wave}`, FIX_STOPPED) : stop(`wave ${wave}`, WAVE_STOPPED) }
    if (last) return (fixing && await repairAfterFixes(wave, defectsByWp)) || verifyPost()
    if (again || !chained) { opened = false; continue }  // a failed close carried the next opening: it did not run
    if (!ok(step(res, 1))) return { stopped: stop(`wave ${waves[i + 1]}`, 'the stage could not be opened') }
    opened = true
  }
}
// pipeline_parts.tests_blocked, sorted, and repairable: those and the other packages not done (design 0115, #358).
const testsBlocked = (wpIds, reports) => wpIds.filter((wp, i) => (reports[i] || {}).status === 'BLOCKED' &&
  reports[i].blocker && typeof reports[i].blocker === 'object' && reports[i].blocker.in === 'acceptance').sort()
const repairable = (wpIds, reports) => {
  const blocked = testsBlocked(wpIds, reports), all = blocked.length && reports.every(Boolean)
  return all ? [blocked, wpIds.filter((wp, i) => !blocked.includes(wp) && !isDone(reports[i])).sort()] : [[], []]
}
const stillOpen = wps => '; the acceptance tests were repaired, and these packages are still open: ' +
  wps.map(wp => [wp, run.work_packages[wp] || {}]).filter(([, rep]) => !isDone(rep))
  .map(([wp, rep]) => `${wp} (${(rep.blocker || {}).in || rep.status || 'no report'})`).join(', ')
// Whether the budget pays for the repair and the rest of the run, counted as budgetAtStart counts it.
const affords = calls => plan.max_agent_calls == null || calls <= plan.max_agent_calls - run.agent_calls
const packagesAfter = wave =>  // of a relaunch's first wave, only the packages it runs
  Object.entries(firstWaveOnly(plan.work_packages)).reduce((n, [w, wps]) => n + (w > wave && wps.length), 0)
const fitsRepair = (wave, blocked, others) => {
  if (others.length) return affords(1 + blocked.length)  // the run stops after it
  return affords(2 + blocked.length + packagesAfter(wave) + reviewCalls(Object.keys(plan.wave_of).length) + (plan.docs ? 1 : 0))
}
const FIX_STOPPED = 'the fix ended with blockers or writes outside ownership'
const WAVE_STOPPED = 'the wave ended with blockers, missing reports or writes outside ownership'
// The test-author repairs the acceptance tests that block these packages: { stopped } when any of it fails, else null.
async function repairTests(wave, wps, where, extra) {
  const open = step(await seqRetry(['open-stage acceptance'], 'open-stage acceptance'), 0)
  if (!ok(open)) return { stopped: stop(where, 'the acceptance stage could not be reopened to repair the tests') }
  const blockers = wps.map(wp => ({ wp, missing: run.work_packages[wp].blocker.missing ?? null }))
  const at = await report(`Repair the acceptance tests (your brief is ${brief('AT')}). The code of wave ${wave} is ` +
    'written, and these packages could not finish because the acceptance tests themselves fail, as JSON:\n' +
    `${JSON.stringify(blockers)}\nFix only the tests these blockers name, or their doubles, so that they test ` +
    'what the criteria say. Do not weaken what a criterion checks and do not touch production code. ' +
    'Run the acceptance command before you report.',
  { agentType: 'test-author', label: 'test-author (repair)', schema: AT_SCHEMA })
  const status = at ? at.status : null, cmd = `close-stage acceptance AT=${status === 'DONE' ? 'done' : 'blocker'}`
  const close = step(await closeSeq([cmd], 'close-stage acceptance'), 0)
  run.stages.push({ stage: `acceptance repair (wave ${wave})`, ok: ok(close), check: close && close.output })
  run.acceptance_repairs.push({ wave, wps, test_author: status, ...extra })
  return status === 'DONE' && ok(close) ? null
    : { stopped: stop(where, 'the test-author could not repair the acceptance tests') }
}
// The repair of a fix cycle (design 0104, #338), once, after its last wave; the packages that wait closed as done.
const awaitingTests = []
const repairAfterFixes = async (wave, byWp) => {
  const wps = awaitingTests.splice(0).sort(), where = `fix wave ${wave}`
  if (!wps.length) return null
  const stopped = !affords(1 + cycleCost(Object.values(byWp).flat()) - Object.keys(byWp).length)
    ? { stopped: stop(where, FIX_STOPPED) } : await repairTests(wave, wps, where, { fix_cycle: run.fix_cycles })
  if (!stopped && reviewed) newPending.push(...wps.map(repairedItem))
  return stopped
}
const repairedItem = wp => ({ type: 'needs validation', source: 'test-author', wp, file: null, kind: 'repaired test',
  claim: 'the repaired test may check less than its criterion asks', how_to_check: 'read its diff against the criterion',
  fact: 'the test-author changed acceptance tests after the review, and no judge read that change' })
// A wave blocked by the acceptance tests, once per wave (0082, 0115): repaired, then resumed or stopped, or null.
async function repairAcceptance(wave, wpIds, output) {
  const [blocked, others] = repairable(wpIds, wpIds.map(wp => run.work_packages[wp]))
  const strays = others.length ? closeRefused(output) : String(output || '').includes('OUTSIDE OWNERSHIP')
  if (repairedWaves.has(wave) || !blocked.length || strays || !fitsRepair(wave, blocked, others)) return null
  repairedWaves.add(wave)
  return await repairTests(wave, blocked, `wave ${wave}`) || resumeWave(wave, blocked, others)
}
async function resumeWave(wave, blocked, others) {  // OwnerMixin.resume_wave: only what was blocked runs again
  const both = [...blocked, ...others].sort(), where = `wave ${wave}`
  const reopen = step(await seqRetry([`open-stage ${wave} --only ${both.join(',')}`], `open-stage ${wave}`), 0)
  if (!ok(reopen)) return { stopped: stop(where, 'the stage could not be opened') }
  const { closeCmd } = await launchWave(wave, blocked, null)
  const again = step(await seq([[closeCmd, ...others.map(wp => `${wp}=blocker`)].join(' ')], `close-stage ${wave}`), 0)
  if (!again) return { stopped: stop(where, lost()) }
  run.stages.push({ stage: `wave ${wave} (after repair)`, ok: ok(again), check: again.output })
  addGateDenials(again.output)
  const known = others.length && !closeRefused(again.output)  // else the stage's check says why
  if (others.length || !ok(again)) return { stopped: stop(where, WAVE_STOPPED + (known ? stillOpen(both) : '')) }
  return { ok: true }
}
// OwnerMixin.hand_to_owners (0124, #377), once a wave: the finished owners change the files a blocker asks for.
const asksPackage = rep => !!rep && rep.status === 'BLOCKED' && !!rep.blocker && rep.blocker.in === 'package' &&
  str(rep.blocker.missing).trim() !== ''
const finishedOwners = (wp, wave) => {
  const text = noRoot(run.work_packages[wp].blocker.missing, str(plan.root)), owners = plan.owners || {}
  const low = lowAscii(text.replace(/(?<![A-Za-z0-9_./-])\.\//g, ''))
  const found = Object.keys(owners).sort().filter(o => o !== wp && isWp(o) && Array.isArray(owners[o]))
    .map(o => [o, named(owners[o], low)]).filter(([, files]) => files.length)
  const before = o => onlyWps.length > 0 && wave === startWave && !onlyWps.includes(o)  // done before the relaunch
  const ended = o => plan.wave_of[o] < wave + (before(o) || isDone(run.work_packages[o]) ? 1 : 0)
  return found.every(([o]) => ended(o)) ? found : []
}
const asked = (wave, wps) => wps.map(wp => `; ${wp} asks for a change in ` + (finishedOwners(wp, wave)
  .map(([o, files]) => `${files.join(', ')}, of ${o}`).join(' and ') || 'a file of no finished package')).join('')
async function handToOwners(wave, wpIds, output) {
  const open = wpIds.filter(wp => !isDone(run.work_packages[wp])), where = `wave ${wave}`
  const wps = open.filter(wp => asksPackage(run.work_packages[wp]))
  const defects = wps.flatMap(wp => finishedOwners(wp, wave).map(([o, files]) => ({ source: 'package', tier: 'floor',
    severity: 'high', wp: o, file: files[0], problem: `${wp} cannot finish without a change in this package`,
    evidence: run.work_packages[wp].blocker.missing, fix: run.work_packages[wp].blocker.missing, for: wp })))
  const takes = wps.length === open.length && wps.every(wp => defects.some(d => d.for === wp)) &&
    defects.every(d => !(d.wp in stuck) && (fixCount[d.wp] || 0) < fixLimit(d.wp))
  if (!wps.length || closeRefused(output)) return null
  if (handedWaves.has(wave) || !takes) return { stopped: stop(where, WAVE_STOPPED + asked(wave, wps)) }
  const before = plan.after_wave ? plan.waves.filter(w => w < wave).pop() : null
  handedWaves.add(wave), checking = before || 0, launches = wps.length + packagesAfter(wave)
  const [blockers, counts, history] = [wps.map(wp => run.work_packages[wp].blocker), { ...fixCount }, { ...fixHistory }]
  const out = await fixCycle(defects.map(({ for: _, ...d }) => d), false), reportOf = wp => run.work_packages[wp]
  checking = null
  wps.forEach((wp, i) => run.handed_over.push({ wp, to: defects.filter(d => d.for === wp).map(d => d.wp), wave,
    fix_cycle: run.fix_cycles, findings: [], blocker: blockers[i] }))
  // Done, or settled by the cycle (0104, 0049). It is no failed attempt that a later fix must hear of.
  const made = wp => isDone(reportOf(wp)) || testsBlocked([wp], [reportOf(wp)]).length > 0 || isFlaky(reportOf(wp))
  defects.filter(({ wp }) => made(wp) && !isFlaky(reportOf(wp)))
    .forEach(({ wp }) => { fixCount[wp] = counts[wp] || 0, fixHistory[wp] = history[wp] || [] })
  const left = defects.filter(d => !made(d.wp)).map(d => `; ${d.wp} did not make the change ${d.for} asked for`)
  const stopped = out.stopped || (left.length ? stop(where, WAVE_STOPPED + left.join(''))
    : before ? await waveChecked(before, wave, out.post[0]) : null)
  return launches = null, phase('Waves'), stopped ? { stopped } : resumeWave(wave, wps, [])
}
// pipeline_repair.py, design 0046: the test-author fixes the confirmed findings on its own files, once per run.
const AT_DIFF = '.claude/state/runs/AT.fix-1.diff'
const REVIEW_WROTE = 'files changed during the review stage (the reviewer must not write)'
const FIX_FAILED_CLOSE = 'the test-author\'s fix did not pass the close of the acceptance stage (see stages)'
const testFileFindings = confirmed => {
  const atFiles = Array.isArray(plan.at_files) ? plan.at_files : [], loose = confirmed.filter(f => !isWp(f.wp))
  if (!atFiles.length || !loose.length) return []
  return loose.filter(f => pathsOf(f.file, str(plan.root)).map(p => ownerOf(p, { AT: atFiles })).find(Boolean) === 'AT')
}
const fitsTestFiles = mine => affords(2 + new Set(mine.map(f => f.axis)).size + (plan.docs ? 1 : 0))
const forgetAddressed = addressed => { const rest = list => list.filter(f => !addressed.includes(f)), rv = run.review
  for (const axis of AXES) lastConfirmed[axis] = rest(lastConfirmed[axis])
  for (const r of rv && typeof rv === 'object' ? [rv, ...AXES.map(axis => rv[axis])] : [])
    if (r && Array.isArray(r.confirmed)) r.confirmed = rest(r.confirmed)
}
// A clean-context re-review of the test-author's fix, per axis, against its diff; then QA's stage reopens.
async function reReviewTestFiles(mine) {
  if (!ok(step(await seq(['open-stage review'], 'open-stage review'), 0)))
    return { stopped: stop('review', 'the review stage could not be opened') }
  const asked = AXES.filter(axis => mine.some(f => f.axis === axis))
  const answers = await parallel(asked.map(axis => () => report(
    reReviewPrompt(axis, mine.filter(f => f.axis === axis), AT_DIFF),
    { agentType: REVIEW_SOURCES[axis], label: `${REVIEW_SOURCES[axis]} (test files)`, schema: RE_REVIEW_SCHEMA })))
  const addressed = []
  asked.forEach((axis, i) => { const rep = answers[i] || {}, said = {}
    for (const v of rep.verdicts || []) if (v && typeof v === 'object') said[v.fingerprint] = v.verdict
    addressed.push(...mine.filter(f => f.axis === axis && said[f.fingerprint] === 'ADDRESSED'))
    listOnce(newPending, (rep.new_findings || []).filter(f => f && typeof f === 'object')
      .map(f => ({ type: 'new finding', source: REVIEW_SOURCES[axis], ...f, axis })))
  })
  const verdict = addressed.length < mine.length ? 'fail' : 'pass'
  const after = await seq([`close-stage review REVIEW=${verdict}`, 'open-stage qa'], 'close-stage review')
  if (!ok(step(after, 0))) return { stopped: stop('review', REVIEW_WROTE) }
  if (!ok(step(after, 1))) return { stopped: stop('review', 'the stage could not be opened') }
  return { addressed }
}
async function repairTestFiles(confirmed) { const mine = testFilesRepaired ? [] : testFileFindings(confirmed)
  if (!mine.length || !fitsTestFiles(mine)) return { confirmed }
  testFilesRepaired = true
  if (!ok(step(await seqRetry(['open-stage acceptance'], 'open-stage acceptance'), 0)))
    return { stopped: stop('review', 'the acceptance stage could not be reopened to fix its findings') }
  const at = await report('Fix these confirmed review findings on your acceptance files ' +
    `(your brief is ${brief('AT')}), as JSON:\n${JSON.stringify(mine)}\nFix only what each finding names, in your zone. Do not weaken what a ` +
    'criterion checks and do not touch production code. Run the acceptance command before you report: it must pass.',
  { agentType: 'test-author', label: 'test-author (findings)', schema: AT_SCHEMA })
  const status = at ? at.status : null, cmd = status === 'DONE' ? 'close-stage acceptance AT=done@1 --expect green --fix'
    : 'close-stage acceptance AT=blocker', close = step(await closeSeq([cmd], 'close-stage acceptance'), 0)
  run.stages.push({ stage: 'acceptance findings', ok: ok(close), check: close && close.output })
  if (status === 'DONE' && !ok(close)) return { stopped: stop('review', FIX_FAILED_CLOSE) }
  let addressed = []
  if (status === 'DONE') {
    const checked = await reReviewTestFiles(mine)
    if (checked.stopped) return checked
    addressed = checked.addressed
  } else if (!ok(step(await seqRetry(['open-stage qa'], 'open-stage qa'), 0))) {
    return { stopped: stop('review', 'the stage could not be opened') }
  }
  forgetAddressed(addressed)
  run.test_file_repairs.push({ findings: mine.length, test_author: status, addressed: addressed.length })
  return { confirmed: confirmed.filter(f => !addressed.includes(f)) }
}
// Phases that passed only on a retry (design 0076) and test files that no suite runs (0097, #312) go to a person.
const noteRetried = verification => { const unrun = verification && verification.unrun_tests
  if (Array.isArray(unrun)) unrunPending = !unrun.length ? [] : [{ type: 'tests never run', files: unrun,
    problem: 'no test of these new files appears in the reports of verify.tests or of the acceptance command: no ' +
      'suite runs them, or their names differ' }]
  for (const f of Array.isArray(verification && verification.flaky) ? verification.flaky : []) {
    const item = { type: 'flaky test', severity: 'medium', tier: 'finish', wp: null, problem: RETRIED_PROBLEM,
      phase: f && f.phase, tests: f && f.tests }
    if (f && !flakyPending.some(p => JSON.stringify(p) === JSON.stringify(item))) flakyPending.push(item)
  }
  return verification
}
// One fix cycle for the eligible defects. `opened`: its first wave is open. A flaky claim goes to a person (0049).
const recordFlaky = (wp, blocker) => {
  run.flaky_claims.push({ wp, fix_cycle: run.fix_cycles, tests: blocker.missing, evidence: blocker.options })
  flakyPending.push({ type: 'flaky test', severity: 'medium', tier: 'floor', wp, problem: FLAKY_PROBLEM,
    tests: blocker.missing, evidence: blocker.options })
  fixCount[wp] = fixLimit(wp)
}
const redMinor = (qa, taken) => {  // OwnerMixin.red_minor (0124, #378): it does not block, but left a test red
  const red = [].concat(qa.red_tests || []).map(t => t && t.defect), had = wp => (fixHistory[wp] || []).some(onlyMinor)
  const found = qa.defects.filter(d => d.kind === 'implementation' && !blocks(d) && red.includes(d.id) && isWp(d.wp) &&
    !(d.wp in stuck) && !had(d.wp) && (fixCount[d.wp] || 0) < fixLimit(d.wp) && !redTried.has(redKey(d)))
  if (!found.length || !hasReport('tests') || !affords(cycleCost([...taken, ...found]))) return []
  return found.map(d => (redTried.set(redKey(d), null), { source: 'qa', ...d }))
}
async function fixCycle(defects, opened) { const short = budgetForCycle(defects)
  if (short) return { stopped: short }
  run.fix_cycles += 1, notDone = new Set(), awaitingTests.length = 0, phase('Fixes')
  const by = groupByWp(defects)
  layoutBy = layoutFor(by)
  for (const wp of Object.keys(by)) fixHistory[wp] = [...(fixHistory[wp] || []), by[wp]]
  const waves = wavesOf(by), byWave = {}
  for (const w of waves) byWave[w] = Object.keys(by).filter(wp => plan.wave_of[wp] === w).sort()
  if (plan.scoped_until_final) scopeNext = Object.keys(by).sort()  // design 0097: every fix, not only this one's
  const out = await runWaves(waves, byWave, by, opened)
  sentLayout(out)
  for (const wp of Object.keys(by)) {
    fixCount[wp] = (fixCount[wp] || 0) + 1, fixedSinceReview.add(wp), fixedSinceQa.add(wp)
    if (isFlaky(run.work_packages[wp])) recordFlaky(wp, run.work_packages[wp].blocker)
  }
  for (const d of defects) sourcesSinceQa.add(d.source)
  return out
}
// OwnerMixin.layout_for, sent_layout (0126, #388): a package's layout findings go to its fix prompt, not its defects.
const LAYOUT_NOTE = 'Layout only: correct it along with the others. It is never a reason to answer BLOCKED.'
const layoutFor = by => Object.fromEntries(Object.keys(by).map(wp => [wp, layoutPending.filter(f => f.wp === wp &&
  ownsAll(wp, pathsOf(f.file, str(plan.root)))).map(({ type: _, ...f }) => ({ ...f, note: LAYOUT_NOTE }))]))
const ownsAll = (wp, ps) => !Object.keys(plan.owners || {})[0] || ps.every(p => ownerOf(unLine(p), plan.owners) === wp)
const sentLayout = out => {  // a package that finished its fix: its layout findings leave pending
  const done = Object.keys(layoutBy).filter(wp => !out.stopped && isDone(run.work_packages[wp]))
  const sent = layoutPending.filter(f => done.flatMap(wp => layoutBy[wp]).some(x => x.fingerprint === f.fingerprint))
  layoutPending = layoutPending.filter(f => !sent.includes(f)), layoutBy = {}
  run.layout_sent.push(...sent.map(f => ({ fix_cycle: run.fix_cycles, wp: f.wp, file: f.file, problem: f.problem })))
  if (sent.length) run.pending = pendingNow()
}
// A stop when the budget cannot pay for wave 0, every package once, both reviewers, QA and the docs.
const budgetAtStart = () => { const most = plan.max_agent_calls
  const wave0 = (startWave === null || amended.length) && plan.acceptance && plan.type !== 'refactor' ? 2 : 0
  const packages = Object.entries(firstWaveOnly(plan.work_packages))
    .filter(([w]) => startWave === null || Number(w) >= startWave).reduce((n, [, wps]) => n + wps.length, 0)
  const minimum = wave0 + packages + reviewCalls(Object.keys(plan.wave_of).length) + 1 + (plan.docs ? 1 : 0)
  if (most == null || minimum <= most) return null
  return stop('budget', `the budget of ${most} agent calls cannot fund the run: it needs at least ${minimum}`)
}
// The agent calls a fix cycle of these defects takes, with the review, QA and docs after it.
const cycleCost = defects => {
  const packages = Object.keys(groupByWp(defects)), scope = new Set([...packages, ...fixedSinceReview])
  const reviewers = !reviewed ? reviewCalls(Object.keys(plan.wave_of).length)
    : AXES.filter(axis => lastConfirmed[axis].some(f => scope.has(f.wp))).length
  const later = launches || (checking === null ? 0 : packagesAfter(checking))
  return packages.length + later + reviewers + 1 + (plan.docs ? 1 : 0)
}
// A stop, with the cycle's defects in pending, when the cycle and the review and QA after it do not fit.
const budgetForCycle = defects => {
  const most = plan.max_agent_calls, needed = cycleCost(defects), left = most - run.agent_calls
  if (affords(needed)) return null
  run.pending = [...run.pending, ...defects.map(d => ({ type: 'over budget', ...d }))]
  return stop('budget', `the budget of ${most} agent calls cannot fund another fix cycle and the review and QA ` +
    `after it: ${needed} needed, ${left} left`)
}
// The baseline makes a phase that already failed a pre-existing failure, of no package. A resumed run keeps the first.
phase('Prepare')
// hooks-check goes first: a session whose guardrail hook does not fire must not pay for a single agent.
const first = await seqRetry(['hooks-check', 'pipeline-plan', 'briefs'], 'prepare', true), hookStep = step(first, 0)
if (hookStep && !ok(hookStep)) {
  const why = hookStep.exit_code === 124 ? lost() : missingScript(hookStep.output) ? NOT_AT_ROOT + RELAUNCH : HOOKS_DEAD
  return stop('prepare', why, { gate: hookStep })
}
const planStep = step(first, 1), plan = ok(planStep) ? lastJson(planStep.output) : null
if (plan && Number.isInteger(plan.bash_timeout_ms)) gateTimeoutMs = plan.bash_timeout_ms
// Only a pipeline-plan that ran and refused the manifest says the manifest is invalid; a lost or empty reply does not.
if (!first) return stop('prepare', lost())
const refused = planStep && planStep.exit_code === 1
if (!plan) return stop('prepare', refused ? 'pipeline-plan failed: the manifest is not valid'
  : 'pipeline-plan produced no readable output', { gate: planStep })
run.verifier_model = plan.verifier_model || null  // design 0061
docsPlanned = !!plan.docs
if (plan.scoped_until_final) run.verifications.mode = 'scoped-until-final'
// The rules reach every agent that writes or judges code: printed when the checksum holds, else as their paths.
const rulesIntact = typeof plan.rules_text === 'string' && plan.rules_text !== '' &&
  textSum(plan.rules_text) === plan.rules_sum
const RULES = rulesIntact ? plan.rules_text
  : plan.rules && plan.rules.length ? ` Rules you must follow (language and common): ${plan.rules.join(', ')}.` : ''
run.rules = rulesIntact ? 'printed' : RULES ? 'pointed' : 'none'
const WAIVERS = Array.isArray(plan.waivers) ? plan.waivers : []
const REVIEW_SOURCES = { spec: 'reviewer', standards: 'standards-reviewer' }
const CALLERS_TRUNCATED = ' The list is truncated; the whole list is in .claude/state/runs/callers.json.'
const diffsRead = (s, t) => ({ spec: [].concat(s.diffs_read || []), standards: [].concat(t.diffs_read || []) })
// Design 0090 (#249): an axis that left package diffs unread reads them once more; what stays unread blocks the OK.
const UNREAD_PROMPT = 'You left these package diffs unread, as JSON: %s. Read each one whole with the Read tool, ' +
  'in parts of about 400 lines, report your findings on them and list them in diffs_read.'
const hasRead = (r, p) => (r.diffs_read || []).some(x => ('/' + String(x).replace(/\\/g, '/')).endsWith('/' + p))
const unreadOf = (r, diffs) => diffs.map(d => d.path).filter(p => !hasRead(r, p))
const readUnread = async (r, agentType, schema, diffs, first, label) => { const unread = unreadOf(r, diffs)
  const again = unread.length ? await report(`${first}\n\n${UNREAD_PROMPT.replace('%s', JSON.stringify(unread))}`,
    { agentType, label: `${label} (unread diffs)`, schema }) : null
  const both = k => [...(r[k] || []), ...((again && again[k]) || [])]
  const merged = again ? { ...r, findings: both('findings'), diffs_read: both('diffs_read'),
    needs_validation: both('needs_validation'), concern_verdicts: both('concern_verdicts'),
    failure_paths: both('failure_paths') } : r, left = unreadOf(merged, diffs)
  if (left.length) unreadPending.push({ type: 'review unread', severity: 'high', source: agentType,
    problem: `${agentType} did not read these package diffs: ${left.join(', ')}`, diffs: left })
  return merged
}
// pipeline_parts.review_calls, review_groups, group_suffix, merge_reviews (0095, #317): each axis reviews in groups.
const REVIEW_GROUP_WPS = 4, REVIEW_GROUP_LINES = 1500
const GROUP_PROMPT = '\nThis review is split by package: review only {wps} in this call, and read their diffs: ' +
  '{paths}. Other calls cover the other packages.'
const MERGED_KEYS = ['findings', 'diffs_read', 'needs_validation', 'concern_verdicts', 'failure_paths']
function reviewCalls(packages) { return 2 * Math.max(1, Math.ceil(packages / REVIEW_GROUP_WPS)) }
const reviewGroups = (diffs, most = null) => {  // most: the groups the budget pays for; more are joined into it
  const groups = [[]]
  for (const d of diffs) {
    const last = groups[groups.length - 1], lines = last.reduce((n, x) => n + (x.lines || 0), d.lines || 0)
    if (last.length && (last.length >= REVIEW_GROUP_WPS || lines > REVIEW_GROUP_LINES)) groups.push([d])
    else last.push(d)
  }
  if (most === null || groups.length <= most) return groups
  const size = Math.ceil(diffs.length / most)
  return Array.from({ length: Math.ceil(diffs.length / size) }, (_, i) => diffs.slice(i * size, (i + 1) * size))
}
const mostGroups = () => (plan.max_agent_calls == null ? null
  : Math.max(1, Math.floor((plan.max_agent_calls - run.agent_calls - 1 - (plan.docs ? 1 : 0)) / 2)))
const UNOWNED_PROMPT = ' Review also the changed files that belong to no package, such as the acceptance tests: git ' +
  'status shows them.'  // the first group's, so no change goes unreviewed
const groupSuffix = (groups, group) => (groups.length === 1 ? ''
  : GROUP_PROMPT.replace('{wps}', () => JSON.stringify(group.map(d => d.wp)))
    .replace('{paths}', () => JSON.stringify(group.map(d => d.path))) + (group === groups[0] ? UNOWNED_PROMPT : ''))
const mergeReviews = reports => (reports.length === 1 ? reports[0] : {
  ...reports[0], ...Object.fromEntries(MERGED_KEYS.map(k => [k, reports.flatMap(r => r[k] || [])])),
  status: reports.some(r => r.status === 'FAIL') ? 'FAIL' : 'PASS' })
const failurePathItem = (groups, reports) => {  // per group: one group's verdicts never hide another's missing ones
  const silent = groups.filter((g, i) => !(reports[i].failure_paths || []).length)
  const reads = silent.flat().reduce((n, d) => n + (d.reads || 0), 0)
  return !reads ? null : { type: 'failure paths not recorded', source: 'reviewer', reads,
    problem: `the package diffs add ${reads} lines that read from outside the process, and the Spec review ` +
      'recorded no failure-path verdict on them' }
}
// RepairMixin._first_reviews: one call per axis and group, each group's unread diffs read once more, merged.
const firstReviews = async (post, callers) => {
  const diffs = ((post[1] && lastJson(post[1].output)) || {}).diffs || []
  const groups = reviewGroups(diffs, mostGroups()), seen = new Set(diffs.map(d => d.wp))
  run.review_cost.groups = groups.map(g => ({ wps: g.length, lines: g.reduce((n, d) => n + (d.lines || 0), 0) }))
  const loose = concernIds(concernPending).map(c => c.wp).filter(wp => !seen.has(wp))  // no diff: the first group
  const std = 'Review the integrated code against section 7 of architecture.md and the rules below. Report only ' +
    'breaches of a written rule: name it in "rule".' + RULES
  const calls = ['reviewer', 'standards-reviewer'].flatMap(axis => groups.map((group, n) => {
    const wps = groups.length === 1 ? null : new Set([...group.map(d => d.wp), ...(n ? [] : loose)])
    const base = axis === 'reviewer' ? 'Review the integrated code according to architecture.md.' + callers +
      concernsPrompt(concernPending, wps) : std
    return { axis, schema: axis === 'reviewer' ? REVIEW_SCHEMA : STANDARDS_SCHEMA, group,
      label: axis + (groups.length > 1 ? ` (group ${n + 1})` : ''), prompt: base + groupSuffix(groups, group) }
  }))
  const reports = await parallel(calls.map(c => () =>
    report(c.prompt, { agentType: c.axis, label: c.label, schema: c.schema })))
  for (const [axis, name] of [['reviewer', 'the reviewer'], ['standards-reviewer', 'the standards reviewer']]) {
    const lost = calls.some((c, i) => c.axis === axis && !reports[i])
    if (lost) return { stopped: stop('review', `${name} returned no report`) }
  }
  unreadPending.length = 0
  const read = await parallel(calls.map((c, i) => () =>
    readUnread(reports[i], c.axis, c.schema, c.group, c.prompt, c.label)))
  const spec = mergeReviews(read.slice(0, groups.length)), item = failurePathItem(groups, read)
  if (item) unreadPending.push(item)
  run.pending = pendingNow()
  return { spec, standards: mergeReviews(read.slice(groups.length)) }
}
// Both reviewers in parallel, one verifier per finding that blocks, the record per axis (never reranked).
const fullReview = async post => {
  phase('Review')
  // What the `callers` step reported, the lines outside the diff that use a changed public symbol; [] without its JSON.
  const foundCallers = post[2] ? lastJson(post[2].output) : null
  const callerItems = foundCallers && Array.isArray(foundCallers.callers) && foundCallers.callers.length ? foundCallers.callers : []
  const callers = callerItems.length
    ? `\nCallers, outside the diff, of the public symbols this change defines or modifies (the reviewer must read them), as JSON:\n${JSON.stringify(callerItems)}\nA change that breaks one of them is a finding on the package that owns the changed symbol, even though the caller's file was not touched.${foundCallers.truncated ? CALLERS_TRUNCATED : ''}`
    : '', first = await firstReviews(post, callers)
  if (first.stopped) return first
  const specR = first.spec, stdR = first.standards
  concernPending.splice(0, concernPending.length, ...concernVerdicts(concernPending, specR.concern_verdicts, specR.findings))
  const marked = withFingerprints([...specR.findings.map(f => ({ ...f, axis: 'spec' })),
    ...stdR.findings.map(f => ({ ...f, axis: 'standards' }))])
  const axes = { spec: marked.slice(0, specR.findings.length), standards: marked.slice(specR.findings.length) }
  const waived = ownedBy(axes.standards.filter(f => waiverFor(f, WAIVERS))
    .map(f => ({ ...f, waiver: waiverFor(f, WAIVERS).reason })))
  const graves = [...axes.spec, ...axes.standards].filter(f => blocks(f, WAIVERS))
  const verdicts = await parallel(graves.map(f => () =>
    report(`Try to refute this finding, as JSON:\n${JSON.stringify(f)}`, { agentType: 'verifier', label: `verify ${f.file}`, schema: VERDICT_SCHEMA, model: plan.verifier_model })))
  // A finding is only dismissed if the verifier refutes it with confidence. Uncertainty never downgrades a blocker.
  const refuted = graves.filter((f, i) =>
    verdicts[i] && verdicts[i].is_real === false && verdicts[i].confidence >= REFUTE_CONFIDENCE)
  const record = {}
  for (const axis of ['spec', 'standards']) {
    const mine = graves.filter(f => f.axis === axis)
    record[axis] = {
      confirmed: splitByOwner(mine.filter(f => !refuted.includes(f)), callerItems, callers && foundCallers.truncated),
      refuted: ownedBy(mine.filter(f => refuted.includes(f))),
      advisory: ownedBy(axes[axis].filter(f => !graves.includes(f) && !waiverFor(f, WAIVERS))) }
  }
  record.standards.waived = waived
  const union = k => [...record.spec[k], ...record.standards[k]]
  run.review = {
    scoped: false, ...record, confirmed: union('confirmed'), refuted: union('refuted'), advisory: union('advisory'),
    waived, opened: ok(post[1]), callers: callerItems.length, diffs_read: diffsRead(specR, stdR),
    failure_paths: specR.failure_paths || [] }
  needsReview = (specR.needs_validation || []).map(i => needsItem('reviewer', i))
  layoutPending = record.standards.advisory.filter(isLayout)
    .map(f => ({ type: 'layout', source: REVIEW_SOURCES.standards, ...f }))
  return closeReview({ spec: record.spec.confirmed, standards: record.standards.confirmed })
}
// Each axis re-reviews its open findings against the fixes' diffs; no verdict is NOT_ADDRESSED, a new one pending.
const AXIS_NAMES = { spec: 'Spec', standards: 'Standards' }
const NO_RE_REVIEW = { spec: 'the reviewer returned no re-review report',
  standards: 'the standards reviewer returned no re-review report' }
// The spec's re_review prompt: one axis, its open findings and the diffs of the fix that should close them.
const reReviewPrompt = (axis, findings, diffs) => `Re-review the fix, on the ${AXIS_NAMES[axis]} axis only. ` +
  'These findings were confirmed before the fix, each with its fingerprint, as JSON:\n' +
  `${JSON.stringify(findings)}\nThe fix's diffs are ${diffs}: read them and the code they changed. ` +
  'For each fingerprint say ADDRESSED or NOT_ADDRESSED, with the line that shows it. For NOT_ADDRESSED, list in ' +
  'evidence every place that is still wrong: the next fix gets that list. ' +
  'A finding with a "scope" is judged only in those files: ' +
  'what its evidence says about other files is another package\'s finding. ' +
  'Report anything new in new_findings: it is recorded and does not block this run.' +
  (axis === 'standards' ? RULES : '')
// pipeline_parts.left_open (0126): the finding with what its re-review says is still open.
const leftOpen = (f, said, e = str((said[f.fingerprint] || {}).evidence)) => (e.trim() ? { ...f, still_open: e } : f)
const reReviewStage = async post => {
  phase('Review')
  const scope = fixedSinceReview, open = {}
  for (const axis of AXES) open[axis] = lastConfirmed[axis].filter(f => scope.has(f.wp))
  const diffs = fixDiffs([...scope].sort(), fixCountAtReview), asked = AXES.filter(axis => open[axis].length)
  const answers = await parallel(asked.map(axis => () => report(reReviewPrompt(axis, open[axis], diffs),
    { agentType: REVIEW_SOURCES[axis], label: `${REVIEW_SOURCES[axis]} (re-review)`, schema: RE_REVIEW_SCHEMA })))
  const reports = Object.fromEntries(asked.map((axis, i) => [axis, answers[i]]))
  for (const axis of asked) if (!reports[axis]) return { stopped: stop('review', NO_RE_REVIEW[axis]) }
  const record = {}, found = []
  for (const axis of AXES) {
    const rep = reports[axis] || {}, said = {}
    for (const v of rep.verdicts || []) if (v && typeof v === 'object') said[v.fingerprint] = v
    const addressed = open[axis].filter(f => (said[f.fingerprint] || {}).verdict === 'ADDRESSED')
    const confirmed = lastConfirmed[axis].filter(f => !addressed.includes(f))
      .map(f => (open[axis].includes(f) ? leftOpen(f, said) : f))
    record[axis] = { confirmed, refuted: [], advisory: [], addressed }
    for (const f of rep.new_findings || []) if (f && typeof f === 'object') found.push({ ...f, axis })
  }
  record.standards.waived = []
  listOnce(newPending, found.map(f => ({ type: 'new finding', source: REVIEW_SOURCES[f.axis], ...f })))
  const union = k => [...record.spec[k], ...record.standards[k]]
  run.review = { scoped: true, ...record, confirmed: union('confirmed'), refuted: [], advisory: [], waived: [], new: found,
    opened: ok(post[1]), callers: 0, failure_paths: (run.review || {}).failure_paths || [] }
  return closeReview({ spec: record.spec.confirmed, standards: record.standards.confirmed })
}
// The Standards findings an acceptance test pins leave the fix queue as pending items; no JSON pins nothing.
const checkPins = async byAxis => { const args = pinnedArgs(byAxis.standards)
  let split = { kept: byAxis.standards, pinned: [] }
  if (args.length) {
    const st = step(await seq([`pinned ${args.join(' ')}`], 'pinned'), 0)
    split = splitPinned(byAxis.standards, ok(st) ? lastJson(st.output) : null)
    listOnce(conflictPending, split.pinned.map(conflictItem))
  }
  Object.assign(run.review.standards, { confirmed: split.kept, pinned: split.pinned })
  run.review.confirmed = [...byAxis.spec, ...split.kept]
  return { spec: byAxis.spec, standards: split.kept }
}
// The next review starts from these findings, no package fixed since; a change at close means someone wrote.
const closeReview = async checked => {
  const byAxis = await checkPins(checked), confirmed = [...byAxis.spec, ...byAxis.standards]
  reviewed = true, lastConfirmed = byAxis, fixedSinceReview = new Set(), fixCountAtReview = { ...fixCount }
  const close = `close-stage review REVIEW=${confirmed.length ? 'fail' : 'pass'}`
  const afterReview = await seq([close, 'open-stage qa'], 'close-stage review')
  if (!ok(step(afterReview, 0)))
    return { stopped: stop('review', 'files changed during the review stage (the reviewer must not write)') }
  return { confirmed }
}
// The diffs of every fix of these packages since the count in `countAt`.
const fixDiffs = (wps, countAt) => wps.flatMap(wp =>
  Array.from({ length: Math.max((fixCount[wp] || 0) - (countAt[wp] || 0), 0) },
    (_, i) => `.claude/state/runs/${wp}.fix-${(countAt[wp] || 0) + 1 + i}.diff`)).join(', ')
// pipeline_parts.qa_texts (design 0097, #326): no full suite in QA's prompt while a full verification is owed.
const QA_AT_END = ' This run verifies the whole project once, at its end: do not run the full suite now, whatever ' +
  'your instructions say. Run the tests in your zone and those of the packages named above, if any.'
const suiteAgain = owed => (owed ? '' : ' and the full suite again'), atEnd = owed => (owed ? QA_AT_END : '')
// QA's pass: whole at first, then a re-check of the packages fixed since, or none (Standards only). Null: no report.
const qaStage = async () => {
  phase('QA')
  const onlyStandards = sourcesSinceQa.size === 1 && sourcesSinceQa.has('standards-reviewer')
  // A report the environment blocked validated nothing: it is never kept, and never re-checked in part.
  const full = !run.qa || sourcesSinceQa.size === 0 || qaEnvironmentBlocked(run.qa)
  const mode = full ? 'full' : onlyStandards ? 'kept' : 'scoped', scope = [...fixedSinceQa].sort()
  const prompt = mode === 'full' ? 'Run the system\'s QA validation according to architecture.md.' +
      guidesSentence(plan.qa_guides || [])
    : 'Re-check the system after a fix, according to architecture.md. ' +
      `Packages fixed since your last pass: ${scope.join(', ')}. ` +
      `The fixes' diffs are ${fixDiffs(scope, fixCountAtQa)}: read them and the code they changed. ` +
      `Your last report listed these defects, as JSON:\n${JSON.stringify(run.qa.defects)}\n` +
      `Run the tests in your zone${suiteAgain(owesFull)}, and add tests only for what the diffs changed. ` +
      'Report every defect that is still open, from that list or new, with the same fields; ' +
      'leave out the ones the fix closed. Do not repeat the rest of your first pass.'
  if (mode !== 'kept') {
    const label = mode === 'full' ? 'qa' : 'qa (re-check)'
    const qa = await report(prompt + RULES + atEnd(owesFull), { agentType: 'qa', label, schema: QA_SCHEMA })
    if (!qa) return null
    run.qa = qa, fixedSinceQa = new Set(), fixCountAtQa = { ...fixCount }, sourcesSinceQa = new Set()
  }
  run.qa_passes.push({ mode, status: run.qa.status, defects: run.qa.defects.length })
  return run.qa
}
const reviewStage = async post => {
  const before = run.agent_calls, out = await (reviewed ? reReviewStage(post) : fullReview(post))
  run.review_cost.calls += run.agent_calls - before  // design 0099, #334
  return out
}
// pipeline.py's failed_verification (0036): { post } when QA's report clears it; { again, post } after a fix; { end }.
const NO_OWNER = 'a verification phase fails and no work package owns the failure (see verification)'
// pipeline_parts.verification_stop_detail: the phases cut by time, by name, else NO_OWNER; then the notes.
const verificationStopDetail = (v, note) => { const timed = ((v && v.phases) || []).filter(p => p && p.timed_out)
    .map(p => `${p.name} after ${p.timeout_s} s${p.budget_shared ? ', Bash budget shared' : ''}`)
  return (timed.length ? `verification timed out (${timed.join(', ')}): raise command_timeout_s in .claude/agentic.json, ` +
    'and BASH_MAX_TIMEOUT_MS in .claude/settings.json if it does not fit' : NO_OWNER) + note
}
const withoutCleared = (v, cleared) => {
  if (!cleared.length || !v || typeof v !== 'object') return v
  const suspects = {}
  for (const [wp, info] of Object.entries(v.suspects || {})) {
    const phases = (info.phases || []).filter(p => !cleared.includes(p))
    if (phases.length) suspects[wp] = { ...info, phases }
  }
  return { ...v, suspects }
}
// pipeline_repair.repair_qa_tests: a failing test of QA's zone goes back to QA once per run (design 0062).
let qaTestsRepaired = false, atTestsRepaired = false
const QA_REPAIR = failing => 'Repair the tests of your zone that fail at verification, according to ' +
  `architecture.md. The failing files and lines, as JSON:\n${failing}\nIf a test is wrong (a limit too tight, a ` +
  'wrong expectation), fix it. If it shows a real defect in the code, leave it red, list it in red_tests and report ' +
  `the defect. Run only these tests${suiteAgain(plan.scoped_until_final)}; do not repeat the rest of your pass.`
const fitsQaRepair = () => affords(2 + (plan.docs ? 1 : 0))
const repairQaTests = async v => {
  const found = (v && v.qa_suspects) || {}, files = Array.isArray(found.files) ? found.files : []
  if (qaTestsRepaired || !files.length || !fitsQaRepair()) return null
  qaTestsRepaired = true
  const opened = step(await seq(['open-stage qa'], 'open-stage qa'), 0)
  if (!ok(opened)) return { end: stop('verification', 'the QA stage could not be opened to repair its tests') }
  const failing = JSON.stringify({ files, lines: found.lines || [] })
  const r = await report(QA_REPAIR(failing) + RULES + atEnd(plan.scoped_until_final),
    { agentType: 'qa', label: 'qa (test repair)', schema: QA_SCHEMA })
  const status = r ? r.status : null, verdict = status === 'PASS' ? 'pass' : 'fail'
  const closed = await closeSeq([`close-stage qa QA=${verdict}`], 'close-stage qa')
  if (!ok(step(closed, 0))) return { end: stop('verification', 'files changed during the QA test repair outside its zone') }
  const defects = r && Array.isArray(r.defects) ? r.defects : []
  run.qa_test_repairs.push({ files, status, defects })
  const eligible = splitByLimit(defects.filter(d => d && d.kind === 'implementation' && blocks(d) && isWp(d.wp))
    .map(d => ({ source: 'qa', ...d })), true)
  run.pending = pendingNow()
  const fixed = eligible.length ? await fixCycle(eligible, false) : null, keys = eligible.map(pendingKey)
  limitPending.push(...stuckPending.filter(p => keys.includes(pendingKey(p))))  // no later report holds them either
  stuckPending = stuckPending.filter(p => !keys.includes(pendingKey(p)))
  if (fixed) return fixed.stopped ? { end: fixed.stopped } : { again: true, post: fixed.post }
  return { again: true, post: ((await fullVerify()) || {}).steps || [] }
}
// pipeline_repair.repair_at_tests: an old test no package owns (0064, 0117), once per run.
const AT_REPAIR = failing => 'Some acceptance tests of your zone that no package of this run owns fail at ' +
  `verification (your brief is ${brief('AT')}), as JSON:\n${failing}\n` +
  'A lint or security line names a finding in a test: fix it without changing what the test checks. Change a ' +
  'test only where architecture.md changed the behaviour it reads, and name that section in the test or its ' +
  'docstring. If the test still describes what the plan wants, do not change it: report BLOCKER with the ' +
  'behaviour it shows. When a line says that the files are the ones this run wrote, find the one that breaks ' +
  'what the failing test checks and fix that file, not the failing test; with none, report BLOCKER. The files in ' +
  '"old" are tests of an earlier cycle that nobody owns in this plan, open for you only in this repair: the same ' +
  'rule holds for them; run them with a command your brief allows, or leave it to the verification that follows. ' +
  'Do not touch production code. Run the acceptance command on the others before you report: they must pass.'
const CHANGED_TEST = 'a test of an earlier cycle was changed to match this plan: check what it still tests'
const repairAtTests = async v => {
  const found = (v && v.at_suspects) || {}, files = Array.isArray(found.files) ? found.files : []
  if (atTestsRepaired || !files.length || !fitsQaRepair()) return null
  atTestsRepaired = true
  const old = found.old || [], opening = `open-stage acceptance${old.length ? ' --old' : ''}`  // design 0117
  const opened = step(await seqRetry([opening], 'open-stage acceptance'), 0), more = old.length ? { old } : {}
  if (!ok(opened)) return { end: stop('verification', 'the acceptance stage could not be opened to repair its tests') }
  const failing = JSON.stringify({ files, lines: found.lines || [], ...more })
  const at = await report(AT_REPAIR(failing), { agentType: 'test-author', label: 'test-author (old tests)',
    schema: AT_SCHEMA }), status = at ? at.status : null
  const cmd = 'close-stage acceptance AT=' + (status !== 'DONE' ? 'blocker'
    : `done@1${old.length ? '' : ' --expect green'} --fix`)  // an old test: the verification that follows judges
  const close = step(await closeSeq([cmd], 'close-stage acceptance'), 0), seen = changedBy((close || {}).output, 'AT')
  if (old.length && status !== 'DONE') more.blocker = at ? at.blocker : null
  run.at_test_repairs.push({ files, status, ...more })
  newPending.push(...old.filter(f => (seen ? seen.includes(f) : status === 'DONE'))
    .map(file => ({ type: 'changed test', source: 'test-author', file, problem: CHANGED_TEST })))
  run.pending = pendingNow()
  if (status !== 'DONE' && close && !closeRefused(close.output)) return null
  if (!ok(close)) return { end: stop('verification',
    "the test-author's repair of old tests did not pass the close of the acceptance stage") }
  return { again: true, post: ((await fullVerify()) || {}).steps || [] }
}
// pipeline_parts.side_findings, RepairMixin.side_repairs (0095, #315): lint and security findings in QA's and AT's zone.
const MISSING_SYMBOL = new RegExp('\\b(?:undefined|undeclared|unresolved|cannot find|could not import|not defined|' +
  'no module named|typecheck|F821|E0401|E0602|E1101|TS2304|TS2305|TS2307)\\b', 'i')
const sideFindings = found => { const lines = ((found && found.lines) || []).map(String)
    .filter(x => /^(lint|security): /.test(x) && !MISSING_SYMBOL.test(x))
  const files = ((found && found.files) || []).filter(f => lines.some(x => x.replace(/\\/g, '/').includes(f)))
  return files.length ? { files, lines } : null
}
const SIDE_REPAIR = failing => `Lint or security findings name tests of your zone, as JSON:\n${JSON.stringify(failing)}\n` +
  'Fix each finding in the test without changing what the test checks. Do not touch production code. Other tests may ' +
  "fail until the packages' fix that follows: leave them, and do not repeat the rest of your work."
const SIDES = [
  { zone: 'QA', key: 'qa_suspects', stage: 'qa', agent: 'qa', record: 'qa_test_repairs', good: 'PASS', passed: 'pass',
    failed: 'fail', schema: QA_SCHEMA, lost: 'the QA stage could not be opened to repair its tests' },
  { zone: 'AT', key: 'at_suspects', stage: 'acceptance', agent: 'test-author', record: 'at_test_repairs', good: 'DONE',
    passed: 'done@1 --fix', failed: 'blocker', schema: AT_SCHEMA,
    lost: 'the acceptance stage could not be opened to repair its tests' }]
const SIDE_REFUSED = 'the close of the stage refused what the repair of its lint findings changed (see stages)'
const sideRepaired = new Set()  // each zone once per run
const sideRepairs = async (v, eligible) => {
  for (const { zone, key, stage, agent: agentType, record, good, passed, failed, schema, lost: unopened } of SIDES) {
    const found = sideFindings((v || {})[key]), most = plan.max_agent_calls
    const fits = most == null || cycleCost(eligible) + 1 <= most - run.agent_calls
    if (!found || sideRepaired.has(zone) || !fits) continue
    sideRepaired.add(zone)
    const opened = step(await seqRetry([`open-stage ${stage}`], `open-stage ${stage}`), 0)
    if (!ok(opened)) return stop('verification', unopened)
    const r = await report(SIDE_REPAIR(found), { agentType, schema, label: `${agentType} (lint repair)` })
    const status = r ? r.status : null, cmd = `close-stage ${stage} ${zone}=${status === good ? passed : failed}`
    const close = step(await closeSeq([cmd], `close-stage ${stage}`), 0)
    run[record].push({ files: found.files, status })
    if (!close || closeRefused(close.output)) return stop('verification', SIDE_REFUSED)
  }
  return null
}
// pipeline_repair.close_mechanical: pending reflex findings on a quality limit that hold now are closed (0062).
const closeMechanical = async impl => { const args = mechanicalArgs(run.pending)
  if (!args.length) return impl
  const answer = step(await seq([`mechanical ${args.join(' ')}`], 'mechanical'), 0)
  const found = ok(answer) ? lastJson(answer.output) : null
  const closed = new Set(found && Array.isArray(found.closed) ? found.closed.filter(k => args.includes(k)) : [])
  if (!closed.size) return impl
  const shut = p => closed.has(mechanicalKey(p))
  run.mechanical_closed.push(...run.pending.filter(shut))
  for (const b of [limitPending, stuckPending, conflictPending, newPending])
    b.splice(0, b.length, ...b.filter(p => !shut(p)))
  qaPending = qaPending.filter(p => !shut(p)), run.pending = pendingNow()
  return impl.filter(d => !shut(d))
}
// RepairMixin.run_rest (design 0117, #362): the run ends at this verification, so what it left out runs once.
const runRest = async () => { const v = run.verification || {}, tests = (v.at_suspects || {}).old || []
  const old = tests.length ? `; tests of an earlier cycle that nobody owns in this plan: ${tests.join(', ')}` : ''
  if (!(v.phases || []).some(p => p && p.cut_after)) return old
  const found = lastJson((step(await seq(['verify --rest'], 'verify --rest'), 0) || {}).output)
  if (!found || typeof found.note !== 'string') return old + '; the phases after the first red one could not be run'
  run.verification_rest = found.phases || []
  return old + found.note
}
// RepairMixin.without_left, leave_security, cleared (0118, #365): red only in security, the run goes on, never to OK.
const withoutLeft = v => { const by = securityBy(v), left = wp => !!by[wp] && by[wp].every(x => securityLeft.has(x))
  if (!Object.keys(by).some(left)) return v
  const kept = Object.entries(v.suspects || {}).map(([wp, s]) => [wp,
    { ...s, phases: (s.phases || []).filter(p => p !== 'security' || !left(wp)) }])
  return { ...v, suspects: Object.fromEntries(kept.filter(([, s]) => s.phases.length)) }
}
const leaveSecurity = async (v, t) => {
  const last = run.verification || {}, red = (last.blocking || []).filter(b => !t.cleared.includes(b))
  if (red.join() !== 'security' || !last.security) return null
  for (const x of last.security.ids) securityLeft.add(x)
  return clearedVerification(v)
}
const clearedVerification = async v => {
  if (String(v.cmd).startsWith('verify --scope')) {  // design 0063: a scoped one is confirmed
    if (!plan.scoped_until_final) return { again: true, post: ((await fullVerify()) || {}).steps || [] }
    owesFull = true  // design 0097: the full one runs at the end
  }
  const res = await seq(['open-stage review', 'callers'], 'open-stage review')
  if (!ok(step(res, 0))) return { end: stop('verification', 'the review stage could not be opened') }
  return { post: [v, ...res.steps] }
}
const triaged = (t = qaTriage(run.verification, run.qa)) => {  // the lines QA's red tests explain are recorded once
  for (const k of t.known) if (!run.qa_known_failures.some(x => x.phase === k.phase && x.line === k.line))
    run.qa_known_failures.push({ fix_cycle: run.fix_cycles, ...k })
  return t
}
async function failedVerification(v) {
  // Each failed verification stays in the result: the run's last verification overwrites the earlier ones.
  const V = run.verification && typeof run.verification === 'object' ? run.verification : {}
  run.verification_failures.push({
    fix_cycle: run.fix_cycles, blocking: V.blocking || [], suspects: V.suspects || {},
    failing: (V.phases || []).filter(p => p.status === 'regression' || p.status === 'fails')
      .map(p => ({ name: p.name, status: p.status, tail: p.tail || [] })) })
  const t = triaged()
  noteSecurity()
  if (t.all_cleared) return clearedVerification(v)
  const defects = verificationDefects(withoutLeft(withoutCleared(run.verification, t.cleared)))
  const owned = new Set(defects.map(d => d.wp))
  defects.push(...t.defects.filter(d => isWp(d.wp) && !owned.has(d.wp)))
  const named = t.open.map(d => `${d.id} (${typeof d.wp === 'string' ? d.wp : 'no WP'})`).join(', ')
  const note = t.open.length ? `; QA's open defects: ${named}` : ''
  if (!defects.length) {
    const V = run.verification || {}, before = ((V.security || {}).ids || []).every(x => securityLeft.has(x)) &&
      [V.qa_suspects, V.at_suspects].every(z => ((z || {}).phases || []).every(p => t.cleared.includes(p)))
    const repaired = (before && await leaveSecurity(v, t)) || await repairQaTests(run.verification) ||
      await repairAtTests(run.verification) || await leaveSecurity(v, t)
    return repaired || { end: stop('verification', verificationStopDetail(run.verification, await runRest() + note)) }
  }
  const eligible = splitByLimit(defects)
  run.pending = pendingNow()
  const left = eligible.length ? null : await leaveSecurity(v, t)
  if (left) return left
  if (!eligible.length) {
    run.detail = (await runRest()).slice(2) || run.detail
    if (plan.docs) run.docs = { skipped: docsSkipReason([], (run.qa || {}).status, run.pending) }
    return { end: run }
  }
  const stopped = await sideRepairs(run.verification, eligible)  // design 0095
  if (stopped) return { end: stopped }
  scopeNext = [...new Set(eligible.map(d => d.wp))].sort()
  const fixed = await fixCycle(eligible, false)
  if (fixed.stopped) return { end: fixed.stopped }
  return { again: true, post: fixed.post }
}
const forgetVerified = v => {  // RepairMixin.forget_verified: a verification passed
  const others = d => d.source !== 'verification', scoped = String(v.cmd).startsWith('verify --scope')
  limitPending.splice(0, Infinity, ...limitPending.filter(d => scoped || others(d)))
  stuckPending = stuckPending.filter(others), run.pending = pendingNow()
  for (const wp of Object.keys(stuck)) if (![...limitPending, ...stuckPending]
    .some(p => p.type === 'blocked fix' && p.wp === wp)) delete stuck[wp]  // nothing else blocked: it can take a fix
}
// RepairMixin.outcome, end_run (0097, #326): the run's end: { end }, or { post } when the full verification owed fails.
const outcome = (open, qa) => {
  run.result = open.length || qa.status === 'BLOCKER' || run.pending.some(p => blocks(p)) ? 'REVIEW' : 'OK'
  return docsNow(open, qa.status)
}
const NOT_VERIFIED_WHOLE = 'no full verification has passed on the final files: the last one was partial, or failed'
const onlyRedTests = (open, qa) => qa.status !== 'BLOCKER' && !open.some(d => blocks(d)) &&  // 0124, #378
  run.pending.some(p => p.type === 'red test') && run.pending.every(p => p.type === 'red test' || !blocks(p))
const isRed = p => ['regression', 'fails'].includes(p.status)
const hasReport = name => ((run.verification || {}).phases || []).some(p => p.name === name && p.report === 'read')
const wholeButRed = () => {  // owner_change.whole_but_red: that verification, with what it cut, looked at everything
  const rest = run.verification_rest, lost = p => p.timed_out || p.cut_after === 'build' || (!rest && p.cut_after)
  return !(run.verification.phases || []).some(lost) && !(rest || []).some(p => p.timed_out || isRed(p))
}
const explains = (t, { blocking = [] } = run.verification || {}) => blocking.length > 0 &&  // owner_change.explains
  blocking.every(b => t.cleared.includes(b) || (t.known.some(k => k.phase === b) && !hasReport(b)))
const SUITE_OWED = 'WHOLE SUITE OWED'  // close-stage --end, closed: QA ran only the tests that changed (0123)
const endRun = async (open, qa, closeQa) => { let docs = outcome(open, qa), rest = ''
  const decides = run.result === 'OK' || docs || onlyRedTests(open, qa)
  const toDocs = () => [docs && plan.codemap && 'codemap', docs && 'open-stage docs'].filter(Boolean)
  const cmds = [decides ? `${closeQa} --end` : closeQa, ...(decides && owesFull ? [] : toDocs())]
  let steps = ((await closeSeq(cmds, 'close-stage qa')) || {}).steps || []
  const closed = ok(steps[0]), partial = decides && !closed && String((steps[0] || {}).output).includes(SUITE_OWED)
  if (!closed && !partial) return { end: stop('qa', 'files changed during the QA stage outside its zone') }
  if (partial || (decides && owesFull)) {
    owesFull = true, Object.assign(run, { result: 'REVIEW', docs: null })  // until this verification passes
    const tail = await fullVerify(false)
    if (step(tail, 0)) run.verification = noteRetried(lastJson(step(tail, 0).output))
    const explained = owesFull && !!step(tail, 0) && explains(triaged())  // 0124: QA's red tests are what fails
    if (explained) rest = (await runRest()).slice(2), owesFull = !triaged().all_cleared || !wholeButRed()
    if (owesFull && !explained) return { post: (tail && tail.steps) || [] }
    run.pending = pendingNow(), docs = outcome(open, qa)
    steps = [null, ...(docs ? ((await closeSeq(toDocs(), 'open-stage docs')) || {}).steps || [] : [])]
  }
  const notes = [qaEnvironmentBlocked(qa) && QA_NOT_RUN_DETAIL, owesFull && NOT_VERIFIED_WHOLE, rest].filter(Boolean)
  if (notes.length) run.detail = notes.join('; ')
  if (docs) await documentStage(steps.slice(1)), run.pending.some(p => blocks(p)) && (run.result = 'REVIEW')
  return { end: run }
}
const runAfterPlan = async () => {
if (!ok(step(first, 2))) return stop('prepare', 'briefs failed', { gate: step(first, 2) })
if (startWave === null) {
  phase('Baseline')
  const base = step(await seq(['baseline'], 'baseline'), 0)
  if (!base) return stop('baseline', lost())
  run.baseline = lastJson(base.output)
  if (!ok(base)) return stop('baseline', BASELINE_ERROR, { gate: base })
}
if ((startWave === null || amended.length) && plan.acceptance) {
  phase('Wave 0')
  if (plan.type === 'refactor') {
    // In a refactor, acceptance is the existing suite: it must be green before anything changes.
    const base = step(await seq(['acceptance --expect green'], 'baseline'), 0)
    run.stages.push({ stage: 'baseline', ok: ok(base), check: base && base.output })
    if (!ok(base)) return stop('wave 0', 'the existing suite is not green before the refactor', { gate: base })
  } else {
    const open = step(await seqRetry(['open-stage acceptance'], 'open-stage acceptance'), 0)
    if (!ok(open)) return stop('wave 0', 'the acceptance stage could not be opened', { gate: open })
    let prompt = amended.length ? `Rewrite only the acceptance tests of these amended criteria: ${amended.join(', ')}.` +
      ` Your brief is ${brief('AT')}. Leave the other criteria's tests as they are.`
      : `Write the acceptance tests. Your brief is ${brief('AT')}: the parts of architecture.md they need.`
    for (let round = 0; ; round += 1) {
      const at = await report(prompt, { agentType: 'test-author', label: round ? 'test-author (revision)' : 'test-author', schema: AT_SCHEMA })
      const state = at && at.status === 'DONE' ? 'done' : 'blocker'
      const close = step(await closeSeq([`close-stage acceptance AT=${state} --expect red${AMEND}`], 'close-stage acceptance'), 0)
      run.stages.push({ stage: round ? 'wave 0 (revision)' : 'wave 0', ok: ok(close), test_author: at, check: close && close.output })
      if (!ok(close)) {
        return stop('wave 0', at && at.status === 'BLOCKER'
          ? 'the test-author cannot test some criterion: architecture.md needs review'
          : 'acceptance did not end up red for the right reason (or files outside its zone were touched)', { test_author: at })
      }
      if (!at || at.status !== 'DONE') return stop('wave 0', 'the test-author returned no usable report', { test_author: at })
      // Red is not enough: a test can fail only because the code does not exist yet and still pass an empty stub.
      const audit = await report(`Audit the acceptance tests against the brief they were written from, ${brief('AT')}. The test-author reports this coverage, as JSON:\n${JSON.stringify(at.coverage)}${SCOPE}`,
        { agentType: 'test-auditor', label: round ? 'test-auditor (revision)' : 'test-auditor', schema: AUDIT_SCHEMA })
      if (!audit) return stop('wave 0', 'the test-auditor returned no report')
      // Design 0090 (#277): verify.lint's findings in the acceptance files go back with the auditor's.
      const lint = (plan.verify || []).includes('lint') ? step(await seqRetry(['at-lint'], 'at-lint'), 0) : null
      const weak = [...audit.findings.filter(f => blocks(f)), ...((lint && lastJson(lint.output)) || {}).findings || []]
      run.test_audit = { rounds: round + 1, weak, advisory: audit.findings.filter(f => !blocks(f)) }
      if (!weak.length) break
      if (round >= 1) {  // design 0088: the auditor can be wrong; a person checks, the run goes on
        auditPending.push(...weak.map(f => needsItem('test-auditor', { ...f, kind: 'weak test', claim: f.problem, fact: f.evidence,
          how_to_check: 'run the test against an empty or trivial implementation: it must fail' })))
        run.pending = pendingNow()
        break
      }
      const reopen = step(await seqRetry(['open-stage acceptance'], 'open-stage acceptance'), 0)
      if (!ok(reopen)) return stop('wave 0', 'the acceptance stage could not be reopened', { gate: reopen })
      prompt = `Revise the acceptance tests (your brief is ${brief('AT')}). An independent auditor found these weak points, as JSON:\n` +
        `${JSON.stringify(weak)}\nStrengthen them: the tests of each criterion must fail against an empty or trivial implementation (a stub that returns nothing, ` +
        'None or a constant) and must cover the criterion\'s "must not". Keep them red for the right reason.' + SCOPE
    }
  }
}
phase('Waves')
const waves = plan.waves.filter(w => startWave === null || w >= startWave)
const wavesRun = await runWaves(waves, firstWaveOnly(plan.work_packages), null, false)
if (wavesRun.stopped) return wavesRun.stopped
let post = wavesRun.post  // the results of the call that closed the last wave: [verify, open-stage review]
while (true) {
  phase('Verification')
  const v = post[0]
  if (!v) return stop('verification', lost())
  run.verification = noteRetried(lastJson(v.output))
  if (!ok(v)) {
    const out = await failedVerification(v)
    if (out.end) return out.end
    post = out.post
    if (out.again) continue
  } else securityPending = []
  forgetVerified(v)
  const reviewed = await reviewStage(post)
  if (reviewed.stopped) return reviewed.stopped
  const repairedFiles = await repairTestFiles(reviewed.confirmed)  // design 0046
  if (repairedFiles.stopped) return repairedFiles.stopped
  const confirmed = repairedFiles.confirmed, qa = await qaStage()
  if (!qa) return stop('qa', 'QA returned no report')
  const broken = qa.defects.filter(d => d.kind === 'implementation' && blocks(d))
  const implDefects = [...confirmed.map(f => ({ source: REVIEW_SOURCES[f.axis], ...f })),
    ...broken.map(d => ({ source: 'qa', ...d }))].filter(d => isWp(d.wp))
  implDefects.push(...redMinor(qa, implDefects))
  const baseline = [...qa.defects.filter(d => d.kind === 'design').map(d => ({ type: 'design', ...d })),
    ...[...confirmed, ...broken].filter(d => !isWp(d.wp)).map(d => ({ type: 'no WP', ...d })), ...needsReview, ...(qa.needs_validation || []).map(i => needsItem('qa', i)), ...qaNotRunItems(qa), ...redTestItems(qa),
    ...qa.defects.filter(d => redTried.get(redKey(d)))  // OwnerMixin.red_left
      .map(d => ({ type: 'blocked fix', source: 'qa', ...d, blocker: redTried.get(redKey(d)) })), ...guideStepItems(qa)]
  const closeQa = `close-stage qa QA=${qa.status === 'PASS' ? 'pass' : 'fail'}`
  qaPending = baseline, stuckPending = []  // judged: the next line lists what is open
  const eligible = implDefects.length ? splitByLimit(implDefects) : []
  run.pending = pendingNow()
  if (eligible.length === 0) {
    const ended = await endRun(await closeMechanical(implDefects), qa, closeQa)  // design 0062
    if (ended.end) return ended.end
    post = ended.post
    continue
  }
  const firstFixWave = wavesOf(groupByWp(eligible))[0]
  const fin = await closeSeq([closeQa, `open-stage ${firstFixWave}`], 'close-stage qa')
  const stopped = !ok(step(fin, 0)) ? await qaOutsideZone(step(fin, 0), firstFixWave)
    : !ok(step(fin, 1)) ? stop(`fix wave ${firstFixWave}`, 'the stage could not be opened') : null
  if (stopped) return stopped
  const fixed = await fixCycle(eligible, true)
  if (fixed.stopped) return fixed.stopped
  post = fixed.post
}
}
return budgetAtStart() || await runAfterPlan()
