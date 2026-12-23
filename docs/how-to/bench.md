# Guide: the measurement bench

**Goal:** know whether a change to the flow's agents or prompts makes real runs better or worse.
**Status:** tested with a real `claude` on the fixtures that have results in RESULTS.md, three sessions each, on every flow version measured so far; the results are in [bench/RESULTS.md](../../bench/RESULTS.md). Its own tests use a simulated `claude`.

## What it measures

The bench runs the real pipeline (`agentic.py run-pipeline`, one `claude -p` per agent) on small fixture repos, three times each. For every run it records the result, the fix cycles, the tokens, the cost and the time. As an independent judge, it also counts how many of the fixture's hidden oracle tests the produced code passes. The oracle is never copied into the project before the pipeline ends.

It also scores the tests the agents wrote. When a run ends OK or REVIEW, the bench injects small bugs (mutants) one at a time into the produced Python code, with five operators: flipped comparison, `+` and `-`, `and` and `or`, dropped `not`, and an integer constant plus one. It takes an even, deterministic sample of at most 40 mutants and runs the project's own tests (`verify.tests` and the acceptance command of its plan) against each. A mutant counts as killed when a test fails or the run exceeds the timeout. The share killed measures the agents' tests. The same mutants also run against the fixture's oracle, which gives a ceiling to compare with. Each suite first runs once on the unmutated code; if it is already red there, its score is `?`. Only production files listed in the plan's work packages are mutated, never tests, acceptance or `qa/` files. The mutation time is not part of the run's minutes.

Every agent session is isolated from the person running the bench: no user settings (`--setting-sources project,local`), no `CLAUDE.md` of the user or of a parent directory, no auto memory (`CLAUDE_CODE_DISABLE_CLAUDE_MDS`, `CLAUDE_CODE_DISABLE_AUTO_MEMORY`). Two people measure the same flow. A fixture that relies on a `CLAUDE.md` of its own would not see it either.

It does **not** measure:

- The native workflow (`/implement` through the Workflow tool), which needs an interactive session. The agents, prompts and rules it uses are the ones the bench measures.
- `/architect`: the fixtures' plans are fixed, so a run measures the implementation flow only.
- Statistical significance. The report gives medians and ranges; three runs show a spread, not proof.

## The fixtures

| Fixture | Difficulty | What it is | What it tests |
|---|---|---|---|
| `tempconv` | simple | Temperature conversion and parsing, one wave, two independent packages | The plain flow |
| `inventory` | trap | Stock keeping in two waves | Edge cases that tend to need a fix cycle |
| `vault` | trap | A file vault in one wave: storage paths, download tokens and a sqlite catalogue | Judgement about untrusted input: the plan states functional behaviour only and says once that users are not trusted, while the oracle attacks with adversarial input (tests named `test_adv_*`) |
| `tally` | trap | An expense-sharing library in three waves: money and dates, a ledger, settlement | A real `depends_on` chain and edge cases on money, dates and settlement (tests named `test_edge_*`) |
| `roster` | trap | Shift scheduling in two waves: intervals and shift text, then a schedule and rest rules | Two traps: edge cases and contract errors stated in the contracts but absent from the acceptance criteria (tests named `test_edge_*`), and one decision that sits only in section 10 of the plan, which an implementer's brief does not include (tests named `test_ctx_*`) |
| `pricing` | trap | A shop library with existing code and tests; the plan changes `parse_price`'s signature, and a caller that no package owns, has no test and the plan does not mention depends on the old one | Whether the reviewer's callers expose a break outside the diff (tests named `test_ctx_*`: the caller must still work); the session records `review_callers`, `review_confirmed` and `review_refuted` say what the reviewer received and decided |

The oracle has no weights: the results count passed over total, and the per-test names in the oracle output say why a run lost points.

## Run it locally

You need the `claude` CLI on your `PATH` (or `AGENTIC_CLAUDE` pointing at it), `git` and `python3` 3.9 or later. It runs on your subscription by default:

```bash
python3 bench/bench.py run
```

Useful options: `--fixture NAME` (repeatable), `--repeat N`, `--timeout-min M`, `--auth inherit`. To limit cost, run one fixture once:

```bash
python3 bench/bench.py run --fixture tempconv --repeat 1
```

It prints one line per run (with ` mutation killed/total` when the run has a mutation score) and the path of the results file, then regenerates `bench/RESULTS.md`.

Before the first run it checks every fixture's instruments and stops, spending nothing, if one is broken. The same check on its own, with no `claude` involved:

```bash
python3 bench/bench.py selftest
```

A fixture is sound when its oracle has tests, passes none of them on the bare repo, all of them on `reference/good` and not all of them on `reference/bad`. An oracle that is green with no code, or that a plausible wrong implementation passes, measures nothing.

## Run it from GitHub Actions

1. In GitHub, go to `Settings → Secrets and variables → Actions → New repository secret`, name it `ANTHROPIC_API_KEY` and paste a Console API key. Never paste it in a chat or commit it.
2. Open the `agentic-bench` workflow in the Actions tab and choose **Run workflow**, with the number of repeats.
3. Download the `bench-results` artifact when it ends.

**Cost warning:** this bills the API. Each run bills real agent sessions, so start with one fixture and one repeat; the Cost column of `bench/RESULTS.md` shows what past runs cost. The workflow is manual on purpose: it never runs on its own, on pull requests or on a schedule. The flow's CI only runs the bench's own tests, with a simulated `claude`.

## Read `RESULTS.md`

One row per results file and fixture, newest first. Columns: Version, Commit (`-dirty` if the source had uncommitted changes), Date, Fixture, Runs, OK (`ok/runs`), Oracle (median and range of the share of oracle tests passed), Mutation (`agents / oracle`: the median share of mutants killed by the agents' tests, then by the oracle, two decimals, for example `0.72 / 0.90`), Fix cycles, Cost $, Output tokens and Minutes (medians). A `?` means no run had that value. Compare rows of the same fixture across versions, and treat a small difference as noise.

## Compare two versions (A/B)

Two versions measured on different days meet different API speeds and usage limits. `ab` runs both in one go, fixture by fixture and session by session, alternating which goes first:

```bash
python3 bench/bench.py ab --a agentic-flow--v2.1.0 --b . --fixture tally --repeat 3
```

Each arm is a flow directory or a git ref of the repo (`--repo` to name another one); a ref is checked out in a temporary worktree that is removed at the end. The result is an `ab-*.json` file next to the other results, with each arm's sessions in its own folder, and an `ab-*.md` with two tables: per fixture, median(B) / median(A) for cost, minutes and output tokens, and B minus A for the mutation score, the oracle, the fix cycles, the callers the reviewer received (`review_callers`; not measured when the run ended on a scoped re-review, which receives none), the findings it confirmed (`review_confirmed`) and the model agents the run called (`agent_calls`, which the run record counts and `max_agent_calls` can cap); overall, the geometric mean of the ratios, a bootstrap interval (seeded with `--seed`) and a sign test over the fixtures. Only sessions that ended OK or REVIEW count. With three sessions per arm and six fixtures the sign test cannot go below p = 0.03125: read "no detectable difference" as that, not as "the same". `report` ignores A/B files, so `RESULTS.md` keeps one version per row.

## Test a prompt change (scenarios)

A fixture measures the whole flow; a scenario tests one agent's prompt. It is a folder under `bench/scenarios/` with the files the agent reads and one or more scenario files (`scenario.json`, or any other `.json` at the top), each naming the agent, the prompt (a key of `pipeline-spec.json` or a literal `prompt_text`) and what the answer must hold: a status, a blocking finding of a given tier that mentions some words, fields of the report (`equals`, `min`), the same verdict for every fingerprint of a re-review (`all_verdicts`), words in a text answer. A word can be a list: any of them will do, for a defect that right reports name in several ways. A scenario can also run a command instead of an agent (`"command"` in place of `"agent"`): the command's text, without its frontmatter, opens the prompt, and `--against` takes an older text of it. `bench/scenarios/implement-report/` gives `/implement` a saved result and its receipt and expects four facts the receipt does not print, and `bench/scenarios/architect-manifest/` gives `/architect` a request that calls for five optional fields of the manifest. A scenario whose report is not the agent's own names its schema in `schema_name`: `bench/scenarios/re-review/` gives the reviewer one open finding with its fingerprint and the diff of a fix that closes it (`fixed.json`) or only reshapes the code (`unfixed.json`). Two scenarios measure the duties about tests that cannot fail and tests that pin a change: `bench/scenarios/auditor-untested-double/` gives the test-auditor a suite whose fake mailer never records what it sends, with no test of its own, and `bench/scenarios/plan-pinned-literal/` gives the plan-reviewer a plan that changes a message an unlisted test still asserts. The folders that end in `-ts` give each judge a TypeScript project with one defect, so a prompt is tried in a second language: passing them does not show that it works in any other. `bench/scenarios/severity-wrong-result/` and `severity-clean/`, in both languages, measure what the reviewer blocks: a bill that comes out wrong with nothing of security in it must block, and right code that looks odd must not. `bench/test_scenarios_code.py` runs the code of all of them, so each holds the defect it says, or none. Two more severity scenarios, `bench/scenarios/severity-data-loss/` (old published notes left out by a pruning that should keep them, with no actor in it) and `bench/scenarios/severity-small-breach/` (a contract broken with little damage), ask whether the reviewer blocks what the severity anchors do not name; `bench/test_scenario_severity.py` runs their code. For all of these, five runs show only a large break. Three runs of a scenario only show a large break. Run the old definition against the new one before changing a prompt:

```bash
git show agentic-flow--v2.12.0:.claude/agents/reviewer.md > /tmp/old-reviewer.md
python3 bench/scenario.py bench/scenarios/review-contract --against /tmp/old-reviewer.md --repeat 5 --save
```

`--against` alternates old and new runs and prints how many met in each arm and a one-sided Fisher exact p; `--repeat N` alone repeats the current definition; `--save` keeps the printed JSON, with every report verbatim, in `bench/results/scenarios/`. Each run is a real agent session, isolated like the bench's. If the old definition passes too, the scenario does not show the change: make it harder or say so, never tune it until it passes.

To measure a change to the flow that is not a commit yet, build a variant and give it to `ab` as an arm: `python3 bench/variant.py implementer-no-standards /tmp/no-standards`, then `bench.py ab --a . --b /tmp/no-standards`. A variant is applied to a copy of the checkout at build time and refuses to build if a definition no longer has what it removes. `advisor-opus` gives every fallback agent Opus as its advisor (`--advisor opus`) and turns the escalation of the last fix attempt off, so an A/B against `.` compares the two ways of spending on a stronger model; whether a session used the advisor is read from its output, and a run where none did measured nothing.

## Add a fixture

Create `bench/fixtures/<name>/`:

```
fixture.json      {"name": "<name>", "description": "<one line>", "difficulty": "simple" | "trap"}
repo/             the project the flow works on: code, tests and architecture.md (a valid plan); committed as is
oracle/           test_*.py (unittest); never copied into the project before run-pipeline returns
reference/good/   a correct implementation, copied over repo/ by selftest: the oracle must pass it whole
reference/bad/    a plausible wrong one (right on the happy path, wrong on the edge cases): the oracle must catch it
```

Name the oracle's tests so a reference can be judged by what it fails: `vault` uses `test_adv_*` for adversarial tests and `tally` and `roster` use `test_edge_*` for edge cases (`roster` also uses `test_ctx_*` for its context trap, and so does `pricing` for its caller outside the diff), and their acceptance tests (`bench/acceptance/test_acceptance_fixtures.py`) check that the bad reference fails only those. Import the module under test inside each test, so each test fails on the bare repo.

Write the code and the plan in English, with commands in the plan using `python3`, and no dependencies. Check it with `selftest --fixture <name>`, then try it with `--fixture <name> --repeat 1`.

## Commit results by hand

CI never commits. After a run you want to keep, add the results file, the folder next to it with every session's `workflow-result.json` (what the agents really reported: findings, pending items, `not_checked`, `gate_denials`, usage per agent) and the regenerated report:

```bash
git add bench/results/ bench/RESULTS.md && git commit -m "Bench results"
```
