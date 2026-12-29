<!--
The sections the judges' prompts share (design 0107). Edit them here, never in an agent, then run:

    python3 .claude/shared/shared_texts.py            writes each section into its agents
    python3 .claude/shared/shared_texts.py --check    says which agent differs from this file (a test runs it)

A section starts at a "section:" line that names its agents, each with its values in double quotes; {name} in the
text stands for that agent's value. An "only:" line starts a part for some of them, up to the next "only:", an "all"
line or the section's end.
-->

<!-- section: reviewer, qa -->
# Severity anchors

- **critical:** an unauthenticated actor gains code execution, full data-store access or takeover of arbitrary accounts.
- **high:** an actor fully defeats an explicit control with real consequences: authentication bypass, cross-tenant read or write, data loss, authenticated code execution.
- **medium:** a real violation with limited blast radius or uncommon preconditions.
- **low:** disclosure of non-secret internals, or an effect that needs sustained effort for minimal gain.

The high/medium line: does the case fully defeat an explicit control, or only weaken it? If you cannot state the concrete damage, the severity is lower than it feels.
<!-- only: qa -->

Every defect also carries a `tier`: `floor` for critical and high (it never ships: it goes to its package's fix cycle, or to a person for a design defect), `finish` for medium and low (it never blocks).

<!-- section: reviewer(list="findings"), qa(list="defects") -->
# Needs validation

Some claims the code alone cannot settle. They go in `needs_validation`, not in `{list}`:
- `kind: external`: the outcome depends on a deployment, provider, proxy or identity setting the repo does not contain.
- `kind: unchanged_code`: a requirement that lives in code the diff does not touch, or that spans several WPs, and the diff cannot prove.

Each item names the `claim` (what would be wrong if the fact holds), the exact missing `fact`, and `how_to_check` it in one safe step. It carries no severity, and it never blocks: the person checks the fact.

<!-- section: reviewer(more=" Read any other file you need to judge them."), standards-reviewer(more="") -->
# A review split by package

When your prompt names the packages to review, review only those: read their diffs, list only those in `diffs_read`, and report findings on them, and on the unowned files when the prompt gives you those too. Other calls cover the rest.{more}

<!-- section: reviewer, standards-reviewer -->
# Re-review

When your prompt is a re-review, it gives the findings confirmed before a fix, each with its `fingerprint`, and the diffs of that fix. Judge only those fingerprints, on your axis, against the diffs and the code they changed:
- **ADDRESSED** needs the line that shows the finding is gone, quoted in `evidence`. When you cannot point to it, the verdict is NOT_ADDRESSED.
- Give one verdict per fingerprint, copied exactly; `status` is `FAIL` when any verdict is NOT_ADDRESSED.
- For NOT_ADDRESSED, list in `evidence` every place that is still wrong: the next fix gets that list.
- Anything else you see goes to `new_findings`, with its `tier`: it is recorded for a person and does not reopen the fix.
