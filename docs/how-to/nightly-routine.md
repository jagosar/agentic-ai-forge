# The nightly evaluation as a routine

You run the flow on a project every night, then read its result the next morning: what went wrong, what the flow could do better, what becomes an issue. This guide turns that reading into a routine that runs on its own and stops only when every finding has an owner.

Status: **not tested**. The commands below exist (`agentic.py receipt`, `/retro`, `/schedule`, `/goal`), but nobody has yet run this routine end to end.

## The shape

The routine is a proactive loop with these parts:
- **A trigger:** a schedule (`/schedule`), in the cloud, so it runs with your computer off.
- **The work:** read the last run's receipt and analyse it.
- **A gate:** a goal (`/goal`) with a condition that can be checked: every finding has an issue, or is dismissed with a reason.
- **A turn limit:** the routine cannot spend all night.
- **State:** written to a file in the repository, so the next night starts where this one stopped.

## 1. Make one manual run reliable

Do it by hand first, on a real result:

1. `python3 .claude/bin/agentic.py receipt`: the deterministic summary of the last run (`.claude/state/runs/workflow-result.json`).
2. `/retro`: four analysts read the receipt and write `docs/retro/<date>-<slug>.md`, with findings that cite `path:line` and, at most, five proposals.
3. For each finding, decide one of three outcomes:
   - an issue (a bug, or a proposal of the report);
   - a note in an existing issue;
   - dismissed, with the reason.

Do this until the outcome is repeatable and dull. A routine cannot fix a step you cannot repeat by hand.

## 2. Keep the state in a file

Add `docs/retro/STATE.md` to the repository:

```markdown
# Nightly evaluation state

## Last run
<date> · <run> · <result> · <n> findings: <n> issues, <n> notes, <n> dismissed

## Waiting for a person
- <finding> (see docs/retro/<file>.md#<anchor>): <why it needs a person>

## Lessons (write them here, not in the chat)
- <date>: <what the routine learned about this project>
```

## 3. The routine

Use a cheaper model for the routine itself. Let the person, or the most capable model, make the judgement calls.

```text
/schedule every day at 07:13: evaluate last night's agentic-flow run in this repository.

/goal: stop when every finding of tonight's /retro report has exactly one outcome in docs/retro/STATE.md (an issue
URL, a note on an existing issue, or "dismissed: <reason>"), or after 30 turns. Steps:
1. python3 .claude/bin/agentic.py receipt; if it exits 1, there was no run: write that in STATE.md and stop.
2. /retro, unless docs/retro/ already holds tonight's report.
3. For each finding: search the open issues first; open an issue only for a new bug or a proposal of the
   report, quoting its path:line; otherwise add a note to the issue it belongs to, or dismiss it with the reason.
4. Update docs/retro/STATE.md and commit it on a branch of its own; never push to main.
```

The condition can be checked: the evaluator reads `STATE.md` from the transcript and counts the outcomes. "The report looks complete" could not be checked.

## 4. What it costs, and when to stop it

- **The metric:** look at the receipt's tokens per accepted package. If fewer than half of the routine's issues survive your review, the routine is creating review work instead of removing it. Tighten the prompt, or go back to step 1.
- **Who is allowed to do what:**
  - opening issues is an outward action, so keep it on a branch and in a repository you own;
  - the routine never merges, never pushes to `main` and never changes the flow's settings.
- **Turning it off:** delete the routine (`/schedule` lists the scheduled routines). `docs/retro/STATE.md` stays, and a person can pick up from it.

## Related

- [The run receipt and /retro](../how-it-works.md): what `receipt` reports and what `/retro` writes.
- Issue 191: the request this guide answers.
