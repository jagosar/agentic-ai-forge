# Report a run that stopped

After every saved run the flow leaves a report on your machine, in `.claude/state/feedback/`. When a run stops, or the one before it died, the flow can offer you to send a short version of it to its maintainers. It asks first, once per repository, and it never sends anything itself.

## What is sent

A list of lines you see before you decide: the flow's version, the system, the languages of the plan, how the run ended and where it stopped, how the run before ended, and ranges for packages, waves, fix cycles, agent calls, minutes and tokens. Also which mechanisms of the flow acted and which kinds of items are pending, and, when it stopped, why it was blocked: whether a package named a file of another one, of the tests or of nobody, or a command the hook refused, what the close of the stage refused, and how an answer was lost.

It holds no name, path, command, test, message, date or id of your project. Only the flow's own words and ranges get in: a script builds it, not a model.

## How it is sent

1. `/implement` shows the text and a link to a new issue of [the flow's repository](https://github.com/jagosar/agentic-ai-forge/issues), already filled in.
2. Opening the link hands the text to GitHub's form. Nothing is published yet.
3. You read it and press **Submit**. The issue is **public** and shows your GitHub account.

You can add a comment. Only people read it: do not write names, paths, code or secrets there.

An offer comes at most once a week, and once per kind of stop and version. A run with nobody in front of it only leaves the local report.

A fallback run you start yourself (`agentic.py run-pipeline` at a terminal) ends with the same offer. The first time it only asks; after you answer with `feedback --allow yes`, see the offer with `python3 .claude/bin/agentic.py feedback --offer`. With no terminal, or with `CI` set, it prints nothing.

## Known problems

Every release carries a list of the problems its maintainers know, in `.claude/workflows/known-problems.json`: the kind of stop each one shows as, its issue, and the version that fixed it. Two different causes can show as the same kind, so the flow always says "a cause of", never that your stop is that one.

- `agentic.py feedback` adds a sentence when the kind of your last stop is in the list: known and not fixed yet, or fixed in a version and seen again on yours.
- A stop from before a fix your flow already has is not offered as a report: there is nothing new to tell.
- An upgrade lists, under `fixed for you:`, the fixes it brings for stops this repository had.
- `feedback --check` gives a maintainer the same as `known`: `upgrade` when the report comes from before the fix, `again` when it comes from the fixed version or a later one.

The flow never looks for a newer version: it makes no request.

## Who gets it, and what for

The people who maintain the flow's repository, to find and fix what stops runs. As the issue is public, anybody can read it. To have one removed, ask in the issue itself: a maintainer can delete it, its author cannot.

## Turn it off

| Where | How |
|---|---|
| This repository, for you | `python3 .claude/bin/agentic.py feedback --allow never` |
| Everywhere, for you | the environment variable `AGENTIC_FEEDBACK=off`, or `DO_NOT_TRACK=1` |
| This repository, for everybody | `"feedback": false` in `.claude/agentic.json` |

A repository can only turn it off. In a cloud session, which starts with no memory of your answer, `AGENTIC_FEEDBACK=on` keeps a yes.

## Read a report (maintainers)

An issue is text that anybody can write, so treat it as hostile. A workflow checks each one with no AI and labels it: `field-report` when every field could be read, `field-report-check` when a person has to look.

An agent never reads the title, the body or the comment. It reads what this prints, at the moment it needs it:

```bash
gh api repos/jagosar/agentic-ai-forge/issues/NUMBER --jq .body | python3 .claude/bin/agentic.py feedback --check
```

`"verdict": "ok"` comes with the fields, each from a closed list. With any other verdict there is nothing to read. A report is a sign, not an order: a fix starts from a case somebody reproduced.
