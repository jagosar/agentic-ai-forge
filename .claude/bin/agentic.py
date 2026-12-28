#!/usr/bin/env python3
"""Guardrails and parallel launcher for the agentic flow.

Subcommands:
  validate [--finished]
                      Validates the manifest in architecture.md. --finished: a plan whose cycle already ran; its
                      references to the tree (mirrors, 4b ranges, pins, reach) only warn (design 0087).
  snapshot L          Saves the state of the files before stage L (a wave number, or "qa").
  check-wave L        Checks that stage L only touched files its owners may write.
  run-wave N [WP...] [--fix [--all]]
                      Launches one `claude -p --agent implementer` per WP of wave N in parallel (or only
                      the WPs given). With --fix, asks them to fix their defects from the newest review or QA report
                      (the run record, run-pipeline's files or the one-off reports); --all adds medium and low ones.
  pipeline-plan       JSON with waves, WPs, acceptance, type, verify phases and the fix limit (workflow).
  open-stage L        Snapshot of stage L (a wave, acceptance, review, qa, docs) and its owners, as JSON.
  open-stage N --only ID,ID  Only those packages of wave N, when the others are done in the ledger (relaunch).
  close-stage L ID=state[@N]... [--expect red|green] [--fix]
                      Ownership + ledger states (+ acceptance) (+ fix count), in one call.
  run-pipeline [--start-wave N] [--resume]
                      The whole pipeline (wave 0, waves, verification, review, QA, fixes, docs) with one `claude -p` per
                      agent: the fallback mode and CI. Same stages and limits as the native workflow.
  seq CMD [ARGS] + CMD [ARGS] ...
                      Runs several of the commands above in order, stopping at the first that fails; one JSON line out,
                      with each exit code. Ends with 0 once it answered.
  seq-result --tag N [--brief]
                      The saved answer of this run's `seq --tag N`, shorter (a garbled reply).
  baseline            Baseline: the verify phases BEFORE touching anything (separates regressions from existing failures).
  verify [--scope WP... | --no-acceptance | --acceptance-only | --rest]
                      Build/types/lint/tests/security phases + green acceptance, compared with the baseline. JSON,
                      with the work packages that own what a failure mentions ("suspects"). --scope, with the
                      manifest's scoped_tests: only those packages' tests and this run's acceptance files (0063).
  after-wave N        Before the next wave opens: what the waves up to N broke, and whose it is (0120). JSON.
  sync-permissions    Adds to .claude/settings.local.json the permissions the agents need.
  save-result [FILE | --from TASK_OUTPUT] [--run RUN_ID]
                      Saves the workflow JSON in .claude/state/runs/workflow-result.json (from FILE, which it
                      deletes, or from stdin). The launcher cannot write in .claude/, a protected path. With --run,
                      adds the token usage of that workflow run, read from Claude Code's own files when they are there.
  feedback [--json]   The last run's feedback report: facts with no name of the project. --offer: the text and the link
                      to send it, when it adds something and the person allowed it (--allow yes|never). --check: reads
                      an issue from stdin and prints only its checked fields.
  receipt [--json] [FILE]
                      The run's receipt (goal, result, changed, verified, not verified, risks, approval needed,
                      metrics), from .claude/state/runs/workflow-result.json alone; no model (design 0052).
  stats               The run history: the first-run OK rate per plan and the stops by class and by version (0071),
                      and the tokens of each workflow run (usage_by_run, 0086).
  usage --run RUN_ID  A workflow run's per-agent usage into usage.jsonl, for a run stopped without a result
                      (0086).
  debt [--json]       The debt ledger: the `shortcut: <limit>, <when to upgrade>` markers in the code. Exit 3 when a
                      marker lacks either part (design 0054).
  briefs              Writes the slice of architecture.md each WP and the test-author need, in .claude/state/briefs/.
  run-acceptance      Wave 0: launches the test-author agent, which writes the acceptance tests before the code.
  acceptance [--all | --expect red|green]
                      Alone: the acceptance tests of this run (the whole command with --all), reusing a result
                      on unchanged code. --expect: the whole command; red in wave 0, green after the waves.
  suite               The tests phase and the whole acceptance command, reusing a result on unchanged code (QA).
  run-review          Launches the code reviewer (read-only) on the integrated result.
  run-qa              Launches the QA agent (`claude -p --agent qa`) on the integrated result.
  run-docs            Launches the doc-updater, which brings the project's documentation up to date (the "docs" zone).
  stack               Detects the repo's languages and compares them with the manifest's "stack". JSON.
  rules-sync          Installs in .claude/rules/agentic/ the common rules and those of each language of the project.
  codemap [PATH]      Generates the code map (files and public symbols) without going through the model.
  callers             JSON: the public symbols of the changed files and their callers outside the diff (for the reviewer).
  pinned FILE:LINE... JSON: which lines an acceptance test pins by reading the file as text.
  mechanical ITEM...  JSON: which mechanical findings (PATH:LINE:width|function|file) hold now (design 0062).
  docs-check          Checks links, anchors and paths cited in the documentation. JSON.
  install [DIR] [--force] [--dry-run] [--allow-dirty]
                      Installs or upgrades the flow in another repo (used by the plugin). Replaces only intact files,
                      keeps edited ones (new version in .claude/state/upgrade/), refuses over uncommitted changes or a run.
  plan-round [--reset]
                      JSON {round, diff, changed_lines}: before each plan review; from round 2, the diff of the
                      fixes since the last round, for the plan-reviewer to check first (design 0092).
  at-lint             JSON: verify.lint's lines in the acceptance files, as findings for the test-author (design 0090).
  update [DIR] [--allow-dirty]
                      install, then `validate --finished` and `quality` in DIR (design 0088). Commits nothing; exit 1
                      when a check fails. Run it from a clone of the flow at the version you want.
  flow-history [--check]
                      Maintainers: writes .claude/flow-history.json, every content the flow ever shipped, from git.
                      --check writes nothing: exit 3 if a published version (or plugin.json's untagged one) is missing.
  version-check
                      Maintainers: fails when plugin.json is not the next version for its notes' strongest prefix.
  release-notes [VERSION]
                      Maintainers: the upgrade notes of VERSION (plugin.json's by default) as a Markdown list.
  doctor [--fix]      JSON: what the flow left stale in this project; each finding is auto (--fix repairs it), route
                      (names the command that does) or mention. Exit 3 while an auto or route finding remains.
  plan-picture        Writes .claude/state/plan.html: the manifest's packages by wave, their dependencies and a table.
  claim ID            Binds the current subagent to a WP or to QA (recorded by the hook).
  status              Shows the ledger: the state of every agent and stage.
  mark ID ESTADO [NOTA]
                      Updates the ledger by hand: running, done, blocker, pass, fail, stopped.
  stop [ID...]        Stops the running agents (all of them if none is given) and records it in the ledger.
  release [ID...]     Frees the claims of those ids (all, without one): only for an agent that was stopped.
  hook                PreToolUse hook (reads JSON from stdin).
  hooks-check         JSON: whether the guardrail hook runs in this session (exit 3 if it does not).
  sessions-check [--ignore ID]...
                      JSON: exit 3 if another Claude Code session used this folder in the last 10 minutes; --ignore
                      forgets sessions the user confirmed closed.
  quality [--init|--update]
                      The clean-code ratchet: function length, nesting, file size and long lines against
                      .claude/quality-baseline.json (exit 3 if something got worse). --init creates it, --update lowers it.

The ledger (.claude/state/ledger.md) is written by this script, not by the model: it survives context
compaction and is the source for answering "how is it going?".

The manifest is a ```json wp-manifest``` block inside architecture.md.
Launcher timeout and authentication: .claude/agentic.json (optional) and AGENTIC_* variables.
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compat  # noqa: E402  - the operating-system layer, next to this file

if __name__ == "__main__" and sys.argv[1:2] == ["hook"]:  # every tool call runs this: load only the guard
    from core import die as _die, root_drift as _root_drift  # noqa: E402
    compat.utf8_stdio()
    _problem = _root_drift()
    if _problem:
        _die(_problem)
    from guardrail import hook as _hook  # noqa: E402
    _hook()  # never returns: it exits 0, or 2 when it blocks

# The modules by domain. Some names are imported only to be re-exported: tests and the acceptance files read them as
# agentic.<name>, and test_definitions.StructureTests checks they are the modules' own objects.
from core import (  # noqa: E402
    ARCH, ARCHIVE_DIR, LEDGER_MD, LEDGER_STATES, QUALITY_BASELINE, ROOT, SKIP_DIRS, STATE, USAGE, ManifestError, die,
    entities, flow_path_refused, is_flow_repo, ledger_note, ledger_read, ledger_render, ledger_update, load_manifest,
    locked_json, maintainer_mode, never_owned_problem, now_hm, refuse_by_hand_plan, root_drift, sibling, stage_of,
    status_to_state, stop, usage_records, with_claims, wps,
)
from manifest_check import (  # noqa: E402
    complexity_warnings, dirty_files, frontmatter_model, known_packs, moved_mirror_warnings, plan_shape_warnings,
    provenance_problems, require_valid, reused_criteria, validate, wave_reach_warnings
)
from repo_scan import (  # noqa: E402
    PATH_RE, callers, codemap, declared_stack, detect_stack, docs_check, pinned, rules_sync
)
from verification import acceptance, attribute, baseline, quality, quality_files, run_command, verify  # noqa: E402
import command_log  # noqa: E402
import run_history  # noqa: E402
from units_scan import port_warnings, shared_unit_warnings  # noqa: E402
from pins_scan import plan_rule_warnings  # noqa: E402
from plan_rules import dated_findings, reach_entries, reach_findings  # noqa: E402
from plan_text import (  # noqa: E402
    missing_sections, plan_round, unowned_files, unowned_selectors, whole_scope_validations
)
from lint_scan import at_lint_findings, lint_warnings, secret_warnings, toolchain_warnings  # noqa: E402
from security_scan import blind_warnings  # noqa: E402
from wave_commands import plan_findings  # noqa: E402
from kept_green import documents_warnings  # noqa: E402
from scoping import until_final_warnings  # noqa: E402
from stage import (  # noqa: E402
    STAGE_LABELS, agent_acceptance, check_stage, close_stage, open_stage, snapshot, stage_label
)
from installer import (  # noqa: E402
    RESULT_FILE, flow_history, flow_history_check, flow_version, install, merge_settings, sync_permissions, update,
    version_check,
)
from launch import (  # noqa: E402
    load_spec, pipeline_plan, render_prompt, run_acceptance, run_docs, run_pipeline, run_qa,
    SEQ_COMMANDS, run_review, run_steps, run_wave, seq, seq_result, structured_report, write_briefs,
)
from guardrail import hook, hooks_check, release_claims, sessions_check  # noqa: E402

__all__ = [
    "ROOT", "QUALITY_BASELINE", "SKIP_DIRS", "USAGE", "is_flow_repo", "maintainer_mode",
    "never_owned_problem", "flow_path_refused", "locked_json", "usage_records", "status_to_state", "validate",
    "frontmatter_model", "require_valid", "PATH_RE", "attribute", "run_command", "quality_files", "merge_settings",
    "structured_report", "run_steps", "render_prompt", "load_spec", "compat", "COMMANDS", "main",
]


# ---------- CLI: one handler per command, with the command's own argument checks and prints ----------

def cmd_hook(args):
    hook()


def cmd_hooks_check(args):
    return hooks_check()


def cmd_sessions_check(args):
    ignore, rest = [], list(args)
    while rest:
        if rest[0] != "--ignore" or len(rest) < 2 or rest[1].startswith("-"):
            die("Uso: sessions-check [--ignore ID]...")
        ignore.append(rest[1])
        rest = rest[2:]
    return sessions_check(ignore)


def cmd_claim(args):
    if not args:
        die("Uso: claim ID")
    registered = os.environ.get("AGENTIC_WP") or args[0] in with_claims(lambda c: None).values()
    print(f"{args[0]} reclamado." if registered
          else f"Warning: the hook did not record {args[0]}. Are the hooks in .claude/settings.json active?")


def require_runnable():
    """The valid manifest of a plan agents may run: a plan for the flow itself stops here, before any state."""
    manifest = require_valid()
    refuse_by_hand_plan(manifest)
    return manifest


def cmd_status(args):
    ledger_render()
    print(LEDGER_MD.read_text(encoding="utf-8"), end="")


def cmd_mark(args):
    if len(args) < 2 or args[1] not in LEDGER_STATES:
        die(f"Uso: mark ID ESTADO [NOTA]  (estados: {', '.join(LEDGER_STATES)})")
    jid, state = args[0], args[1]
    if jid not in entities(require_valid()):
        die(f"{jid} does not exist in the manifest.")
    prev = ledger_read().get(jid, {})
    fields = dict(state=state, stage=stage_of(jid), mode=prev.get("mode", "workflow"), note=" ".join(args[2:]))
    if not prev:
        fields["started"] = now_hm()
    ledger_update(jid, **fields)
    print(f"{jid}: {state}")


def cmd_stop(args):
    stop(args)


def cmd_release(args):
    """Frees a stopped agent's claim so a resumed run's new agent can claim (design 0040)."""
    known = entities(require_valid())
    for jid in args:
        if jid not in known:
            die(f"{jid} does not exist in the manifest.")
    freed = release_claims(args)
    for agent_id, jid in freed:
        print(f"Released {jid} (agent {agent_id}).")
        ledger_note(jid, "claim released by hand")
    if not freed:
        print("Nothing to release.")


def plan_provenance(references, dirty=None):
    """The provenance of section 4b: dies on an error, returns the warnings. references=False (a run's start): the
    file:line of a read row is not looked up, since the cycle may have edited it (design 0042)."""
    text = ARCH.read_text(encoding="utf-8") if ARCH.exists() else ""
    errors, warnings = provenance_problems(text, references, dirty) if text else ([], [])
    if errors:
        die("Invalid manifest:\n  " + "\n  ".join(errors))
    return warnings


def finished_warnings(dirty):
    """validate --finished (design 0087, issue 276): a plan whose cycle already ran is history, not a contract with
    the current tree. Its shape still has to hold (exit 1 otherwise); what depends on the files the cycle changed
    (mirrors, section 4b's ranges, pins) only warns. Returns (manifest, those warnings)."""
    manifest = require_valid(references=False)
    shape = set(validate(manifest, references=False))
    later = [e for e in validate(manifest, references=True, dirty=dirty) if e not in shape]
    shape_4b = plan_provenance(references=False)  # dies on a row's shape
    text = ARCH.read_text(encoding="utf-8") if ARCH.exists() else ""
    errors_4b, warnings_4b = provenance_problems(text, references=True, dirty=dirty) if text else ([], [])
    later += errors_4b + [w for w in warnings_4b if w not in shape_4b]
    return manifest, shape_4b + moved_mirror_warnings(manifest, dirty) + [f"finished plan: {e}" for e in later]


def dated_plan_findings(manifest, text, finished):
    """(errors, warnings) of the dated plan rules: wave reach (design 0083), cited sections (0088) and refused
    commands (0122). A finished plan's are history: warnings. A reach finding adds the entries to paste (issue 281)."""
    reach = wave_reach_warnings(manifest, text)
    reach_errors, reach_warnings = reach_findings(manifest, reach)
    section_errors, section_warnings = dated_findings(manifest, "sections", missing_sections(text))
    asked, named = plan_findings(manifest, text)
    asked_errors, asked_warnings = dated_findings(manifest, "commands", asked)
    errors = reach_errors + section_errors + asked_errors
    warnings = reach_warnings + section_warnings + asked_warnings + named
    paste = reach_entries([f for f in reach if f in reach_warnings or any(e.startswith(f) for e in reach_errors)])
    if finished:
        return [], warnings + [f"finished plan: {e}" for e in errors]
    if paste:
        (errors if reach_errors else warnings).append(f"paste into the manifest, then write each reason:\n    {paste}")
    return errors, warnings


def cmd_validate(args):
    if args not in ([], ["--finished"]):
        die("Usage: validate [--finished]")
    dirty = dirty_files()  # once per validate: a range the run's own edits moved is a warning (design 0048)
    if args:
        manifest, warnings = finished_warnings(dirty)
    else:
        manifest = require_valid(references=True, dirty=dirty)
        warnings = moved_mirror_warnings(manifest, dirty) + plan_provenance(references=True, dirty=dirty)
    text = ARCH.read_text(encoding="utf-8") if ARCH.exists() else ""
    errors, dated = dated_plan_findings(manifest, text, finished=bool(args))
    if errors:
        print("Invalid manifest:\n  " + "\n  ".join(errors), file=sys.stderr)
        sys.exit(1)
    print("Manifest valid.")
    for warning in (complexity_warnings(manifest) + plan_shape_warnings(manifest, text)
                    + dated + warnings + unowned_files(manifest, text) + unowned_selectors(manifest, text)
                    + whole_scope_validations(manifest, text)
                    + reused_criteria(manifest, text) + shared_unit_warnings(manifest) + port_warnings(manifest)
                    + plan_rule_warnings(manifest)
                    + command_log.timeout_warnings() + command_log.suite_time_warnings()
                    + command_log.rerun_warnings(manifest)
                    + command_log.verify_share_warnings(manifest) + lint_warnings(manifest)
                    + toolchain_warnings(manifest) + secret_warnings(manifest) + blind_warnings(manifest)
                    + until_final_warnings(manifest) + documents_warnings(manifest)):
        print(f"warning: {warning}")


def cmd_run_qa(args):
    run_qa(require_runnable())


def cmd_pipeline_plan(args):
    if args:
        die("Uso: pipeline-plan")
    sibling("feedback").start()  # before the log of the run before is gone (design 0101)
    command_log.reset()  # a run starts here: its timings and its reused results are its own
    manifest = require_runnable()
    plan_provenance(references=False)
    pipeline_plan(manifest)


def cmd_quality(args):
    return quality(args)


def cmd_open_stage(args):
    if not args:
        die("Uso: open-stage N|acceptance|review|qa [--only ID,ID]")
    if args[1:] == ["--old"] and args[0] == "acceptance":  # design 0117
        return open_stage(require_valid(), "acceptance", old=True)
    only = args[2].split(",") if args[1:2] == ["--only"] and len(args) == 3 and args[0].isdigit() else None
    if len(args) > 1 and only is None:
        die("Uso: open-stage N --only ID,ID (a wave number and the packages to relaunch)")
    open_stage(require_valid(), stage_label(args[0]), only)


def cmd_close_stage(args):
    if not args:
        die("Usage: close-stage N|acceptance|review|qa ID=state[@N]... [--expect red|green] [--fix] [--end]")
    close_stage(require_valid(), stage_label(args[0]), args[1:])


def cmd_briefs(args):
    info = write_briefs(require_valid())
    print(json.dumps({"full_words": len(ARCH.read_text(encoding="utf-8").split()), "briefs": info}))


def cmd_seq(args):
    seq(args)


def cmd_seq_result(args):
    seq_result(args)


def cmd_run_pipeline(args):
    run_pipeline(require_runnable(), args)


def cmd_verify(args):
    manifest = require_valid()
    scope = None
    if args == ["--rest"]:  # design 0117
        return sibling("verify_rest").rest(manifest)
    parts = {"--no-acceptance": "head", "--acceptance-only": "acceptance"}  # design 0080
    if args[:1] and args[0] in parts and len(args) == 1:
        verify(manifest, None, parts[args[0]])
    if args:
        known = set(wps(manifest))
        if args[0] != "--scope" or len(args) < 2 or any(a not in known for a in args[1:]):
            die("Usage: verify [--scope WP-NN ...] (package ids of the manifest)")
        scope = args[1:]
    verify(manifest, scope)


def cmd_after_wave(args):
    manifest = require_valid()
    if len(args) != 1 or not args[0].isdigit() or int(args[0]) not in {wp["wave"] for wp in wps(manifest).values()}:
        die("Usage: after-wave N (a wave of the manifest)")
    sibling("after_wave").check(manifest, int(args[0]))


def cmd_baseline(args):
    manifest = require_valid()
    sibling("run_base").record()  # the commit this run begins from (design 0105)
    baseline(manifest)


SAVE_RESULT_USAGE = "Uso: save-result [FILE | --from TASK_OUTPUT] [--run RUN_ID]"


def _save_result_args(args):
    """(FILE or None, RUN_ID or None, TASK_OUTPUT or None) of save-result's command line: at most one of each, in any
    order, and never both FILE and --from."""
    rest, found = list(args), {}
    for flag in ("--run", "--from"):
        if flag in rest:
            i = rest.index(flag)
            if i + 1 >= len(rest) or rest[i + 1].startswith("--"):
                die(SAVE_RESULT_USAGE)
            found[flag] = rest[i + 1]
            del rest[i:i + 2]
    if len(rest) > 1 or any(a.startswith("--") for a in rest) or (rest and "--from" in found):
        die(SAVE_RESULT_USAGE)
    return (rest[0] if rest else None), found.get("--run"), found.get("--from")


def _result_in(text):
    """Design 0085 (issue 267): the run's result in a Workflow task's output, which also holds other lines: the whole
    text when it is that JSON, else the last JSON object starting a line that holds "result", the Workflow wrapper
    first. None when none does."""
    decoder, found, wrapper = json.JSONDecoder(), None, None
    starts = [0] + [i + 1 for i, ch in enumerate(text) if ch == "\n" and text[i + 1:i + 2] == "{"]
    for start in starts:
        try:
            value, _ = decoder.raw_decode(text, start)
        except ValueError:
            continue
        if isinstance(value, dict) and "result" in value:
            found = value
            wrapper = value if any(k in value for k in WORKFLOW_WRAPPER_KEYS) else wrapper
    return wrapper or found


def _usage_note(data, run):
    """Adds the native run's usage to the result (design 0027) and returns what to say about it. A result that
    carries its own usage keeps it; a run whose files cannot be read costs nothing but the usage."""
    if "usage" in data:
        return " · usage: kept"
    found, reason = sibling("workflow_usage").usage_for(run)
    if not found:
        return f" · usage: not recorded ({reason})"
    data["usage"] = found
    sibling("workflow_usage").record_usage(found, run)  # design 0086: usage.jsonl in workflow mode too
    missing = f", {found['missing']} without a transcript" if found["missing"] else ""
    return f" · usage: {len(found['by_agent'])} agent(s){missing}"


WORKFLOW_WRAPPER_KEYS = ("summary", "agentCount", "logs")


def _unwrapped(data):
    """The run's record from the Workflow tool's output, which wraps it as {summary, agentCount, logs, result: {...}}
    (design 0056, issue 205); a record that is not wrapped comes back as it is."""
    inner = data.get("result")
    if not isinstance(inner, dict) or not any(k in data for k in WORKFLOW_WRAPPER_KEYS):
        return data
    return dict(inner, workflow={k: data[k] for k in ("summary", "agentCount") if k in data})


def cmd_save_result(args):
    # The launcher cannot write in .claude/ (a protected path): this saves the workflow JSON here, read from stdin.
    # With FILE (e.g. .agentic-result.json at the root), it reads and deletes it; without it, it reads stdin.
    # With --run, the workflow run's token usage is read from Claude Code's files and saved with it.
    name, run, task_output = _save_result_args(args)
    src = (ROOT / name) if name else None  # an absolute name stays absolute
    if src is not None and (src.resolve() != (ROOT / RESULT_FILE).resolve() or not src.is_file()):
        die(f"save-result: only {RESULT_FILE}, at the repo root, is read (and then deleted).")
    try:
        if task_output:  # read as UTF-8 here, never printed by the launcher (design 0085); the file stays
            data = _result_in(Path(task_output).read_text(encoding="utf-8", errors="replace"))
            if data is None:
                die(f"save-result: no run result (a JSON object with \"result\") in {task_output}.")
        else:
            data = json.loads(src.read_text(encoding="utf-8")) if src else json.loads(compat.read_stdin_text())
    except OSError as e:
        die(f"save-result: cannot read {task_output}: {e.strerror or e}")
    except json.JSONDecodeError as e:
        die(f"save-result: not valid JSON: {e}")
    if not isinstance(data, dict):
        die("save-result: the workflow's result is a JSON object.")
    data = _unwrapped(data)
    note = _usage_note(data, run) if run is not None else ""
    data["timings"] = command_log.timings()
    data = run_history.stamp(data, run)  # design 0071: the version, the run id and the stop's class
    out = STATE / "runs" / "workflow-result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    report = "; feedback report: `agentic.py feedback`" if run_history.record(data) else ""  # once the result is safe
    if src:
        src.unlink()  # only once it is saved
    stop = f" [stop: {data['stop_class']}]" if data.get("stop_class") else ""
    print(f"Saved to {out.relative_to(ROOT)} (result: {data.get('result', '?')}){report}{note}{stop}")


def cmd_stats(args):
    if args:
        die("Usage: stats")
    try:
        usage = sibling("workflow_usage").usage_by_run(usage_records())  # design 0086: tokens per workflow run
    except (OSError, ValueError):
        usage = {}  # a damaged usage.jsonl never costs the history
    print(json.dumps(dict(run_history.stats(), usage_by_run=usage)))


def cmd_usage(args):
    """usage --run RUN_ID: a workflow run's per-agent usage into usage.jsonl, for a run stopped without a result."""
    if len(args) != 2 or args[0] != "--run":
        die("Usage: usage --run RUN_ID")
    workflow_usage = sibling("workflow_usage")
    found, reason = workflow_usage.usage_for(args[1])
    if not found:
        die(f"usage: {reason}")
    written = workflow_usage.record_usage(found, args[1])
    print(json.dumps({"run": args[1], "total": found["total"], "agents": len(found["by_agent"]),
                      "recorded": written, "missing": found["missing"]}))


def cmd_receipt(args):
    as_json = "--json" in args
    rest = [a for a in args if a != "--json"]
    if len(rest) > 1 or any(a.startswith("--") for a in rest):
        die("Usage: receipt [--json] [FILE]")
    path = (ROOT / rest[0]) if rest else STATE / "runs" / "workflow-result.json"
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        die(f"receipt: no run record to read at {path} ({e.__class__.__name__}).")
    if not isinstance(record, dict):
        die("receipt: the run record is not a JSON object.")
    text = ARCH.read_text(encoding="utf-8") if ARCH.exists() else ""
    title = next((x.lstrip("# ").replace("Architecture: ", "", 1) for x in text.splitlines() if x.startswith("# ")),
                 None)
    receipt = sibling("receipt")
    data = receipt.build_receipt(record, title)
    print(json.dumps(data, ensure_ascii=False) if as_json else receipt.render_receipt(data))


def cmd_feedback(args):
    if args not in ([], ["--json"]):
        answer = sibling("feedback_issue").command(args, compat.read_stdin_text)  # design 0102
        if answer is None:
            die("Usage: feedback [--json | --offer | --allow yes|never | --check]")
        if answer[0]:
            print(answer[0])
        return answer[1]
    feedback = sibling("feedback")
    report = feedback.last_report()
    if report is None:
        die("feedback: there is no feedback report yet; every saved run leaves one.")
    print(json.dumps(report, ensure_ascii=False) if args
          else feedback.render(report) + sibling("known_problems").text(report))


def cmd_mechanical(args):
    """Always exits 0: an instrument never stops the run."""
    try:
        found = sibling("mechanical").check(args)
    except Exception as e:  # noqa: BLE001 - the engines keep every item when the answer is missing
        print(f"[agentic] mechanical skipped: {type(e).__name__}: {e}", file=sys.stderr)
        found = {"closed": [], "kept": list(args)}
    print(json.dumps(found, ensure_ascii=False))
    sys.exit(0)


def cmd_debt(args):
    if any(a != "--json" for a in args):
        die("Usage: debt [--json]")
    debt = sibling("debt")
    found, malformed = debt.markers()
    print(json.dumps({"shortcuts": found, "malformed": malformed}, ensure_ascii=False) if args
          else debt.render(found, malformed), end="" if not args else "\n")
    return 3 if malformed else 0


def cmd_sync_permissions(args):
    sync_permissions(require_valid())


def cmd_run_docs(args):
    run_docs(require_runnable())


def cmd_stack(args):
    declared, detected = declared_stack(), detect_stack()
    print(json.dumps({"declared": declared, "detected": detected, "packs": known_packs(),
                      "flow_version": flow_version(),  # the plan's flow_version (design 0079)
                      "undeclared": sorted(set(detected) - set(declared)) if declared else []}, ensure_ascii=False))


def cmd_rules_sync(args):
    rules_sync()


def cmd_callers(args):
    callers()


def cmd_pinned(args):
    pinned(args)


def optional_manifest():
    """The manifest, or None before the plan exists: the architect may generate a code map first."""
    try:
        return load_manifest()
    except ManifestError:
        return None


def cmd_codemap(args):
    manifest = optional_manifest()
    target = args[0].replace("\\", "/") if args else None
    if target and (not target.endswith(".md") or target.startswith("/") or Path(target).is_absolute()
                   or ".." in Path(target).parts or not (ROOT / target).resolve().is_relative_to(ROOT.resolve())
                   or target == "architecture.md" or target.startswith((".claude/", ARCHIVE_DIR))):
        die(f"codemap: the map is a .md path inside the repo, outside .claude/, {ARCHIVE_DIR} and architecture.md.")
    codemap(manifest, args[0] if args else None)


def cmd_docs_check(args):
    docs_check(optional_manifest())


def cmd_install(args):
    flags = {a for a in args if a.startswith("--")}
    if flags - {"--force", "--dry-run", "--allow-dirty"}:
        die("Uso: install [DIR] [--force] [--dry-run] [--allow-dirty]")
    dirs = [a for a in args if not a.startswith("--")]
    install(Path(dirs[0] if dirs else os.getcwd()), force="--force" in flags, dry_run="--dry-run" in flags,
            allow_dirty="--allow-dirty" in flags)


def cmd_plan_round(args):
    """Design 0092 (issue 293): JSON {"round", "diff", "changed_lines"} for the plan review about to start."""
    if args not in ([], ["--reset"]):
        die("Usage: plan-round [--reset]")
    if not ARCH.exists():
        die(f"{ARCH} does not exist. Run /architect first.")
    print(json.dumps(plan_round(reset=bool(args))))


def cmd_at_lint(args):
    """Design 0090 (issue 277): JSON {"findings": [...]}: verify.lint's lines in the acceptance zone; always exit 0."""
    if args:
        die("Usage: at-lint")
    print(json.dumps({"findings": at_lint_findings(require_valid())}))


def cmd_update(args):
    flags = {a for a in args if a.startswith("--")}
    dirs = [a for a in args if not a.startswith("--")]
    if flags - {"--allow-dirty"} or len(dirs) > 1:
        die("Usage: update [DIR] [--allow-dirty]")
    return update(Path(dirs[0] if dirs else os.getcwd()), allow_dirty="--allow-dirty" in flags)


def cmd_flow_history(args):
    if args not in ([], ["--check"]):
        die("Uso: flow-history [--check]")
    if not args:
        print(json.dumps(flow_history()))
        return 0
    summary = flow_history_check()
    print(json.dumps(summary))
    return 0 if summary["ok"] else 3


def cmd_version_check(args):
    if args:
        die("Uso: version-check")
    summary = version_check()
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["ok"] else 3


def cmd_release_notes(args):
    if len(args) > 1:
        die("Uso: release-notes [VERSION]")
    try:
        print(sibling("upgrade").release_notes(args[0] if args else flow_version()), end="")
    except ValueError as e:
        die(str(e))


def cmd_doctor(args):
    if args not in ([], ["--fix"]):
        die("Uso: doctor [--fix]")
    summary = sibling("doctor").report(fix=bool(args))
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["ok"] else 3


def cmd_plan_picture(args):
    if args:
        die("Uso: plan-picture")
    manifest = require_valid()
    packages = manifest.get("work_packages", [])
    out = STATE / "plan.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(sibling("plan_picture").render(manifest), encoding="utf-8")
    print(json.dumps({"path": out.relative_to(ROOT).as_posix(), "packages": len(packages),
                      "waves": len({wp.get("wave") for wp in packages})}))


def cmd_run_acceptance(args):
    run_acceptance(require_runnable())


def cmd_run_review(args):
    run_review(require_runnable())


def cmd_acceptance(args):
    if args[:1] == ["--expect"] and args[1:2] in (["red"], ["green"]):
        return acceptance(require_valid(), args[1])
    if args not in ([], ["--all"]):
        die("Uso: acceptance [--all | --expect red|green]")
    return agent_acceptance(require_valid(), whole=bool(args))


def cmd_suite(args):
    if args:
        die("Uso: suite")
    return sibling("reuse").agent_suite(require_valid())


def stage_arg(cmd, args):
    """The stage of snapshot, check-wave and run-wave: a wave number, or a label (not for run-wave)."""
    if not args or not (args[0].isdigit() or (args[0] in STAGE_LABELS and cmd != "run-wave")):
        die(f"Uso: {cmd} N" + ("" if cmd == "run-wave" else " | " + " | ".join(STAGE_LABELS)))
    return args[0]


def cmd_snapshot(args):
    snapshot(stage_arg("snapshot", args))


def cmd_check_wave(args):
    return 0 if check_stage(require_valid(), stage_arg("check-wave", args)) else 3


def cmd_run_wave(args):
    label, rest = stage_arg("run-wave", args), args[1:]
    if "--all" in rest and "--fix" not in rest:
        die("Uso: run-wave N [WP...] [--fix [--all]]")
    run_wave(require_runnable(), int(label), only=[a for a in rest if a not in ("--fix", "--all")],
             fix="--fix" in rest, include_all="--all" in rest)


COMMANDS = {
    "hook": cmd_hook, "hooks-check": cmd_hooks_check, "claim": cmd_claim, "status": cmd_status, "mark": cmd_mark,
    "stop": cmd_stop, "release": cmd_release,
    "validate": cmd_validate, "run-qa": cmd_run_qa, "pipeline-plan": cmd_pipeline_plan,
    "quality": cmd_quality, "open-stage": cmd_open_stage, "seq-result": cmd_seq_result, "stats": cmd_stats,
    "usage": cmd_usage,
    "close-stage": cmd_close_stage, "briefs": cmd_briefs, "seq": cmd_seq, "run-pipeline": cmd_run_pipeline,
    "verify": cmd_verify, "baseline": cmd_baseline, "save-result": cmd_save_result,
    "sync-permissions": cmd_sync_permissions, "run-docs": cmd_run_docs, "stack": cmd_stack,
    "rules-sync": cmd_rules_sync, "callers": cmd_callers, "pinned": cmd_pinned, "codemap": cmd_codemap,
    "mechanical": cmd_mechanical,
    "docs-check": cmd_docs_check,
    "install": cmd_install, "update": cmd_update, "flow-history": cmd_flow_history, "release-notes": cmd_release_notes,
    "version-check": cmd_version_check,
    "at-lint": cmd_at_lint, "plan-round": cmd_plan_round,
    "run-acceptance": cmd_run_acceptance, "run-review": cmd_run_review, "acceptance": cmd_acceptance,
    "suite": cmd_suite,
    "snapshot": cmd_snapshot, "check-wave": cmd_check_wave, "run-wave": cmd_run_wave, "doctor": cmd_doctor,
    "plan-picture": cmd_plan_picture, "sessions-check": cmd_sessions_check, "receipt": cmd_receipt,
    "feedback": cmd_feedback,
    "debt": cmd_debt, "after-wave": cmd_after_wave,
}


# The steps whose seconds a run's result reports: the ones the engines issue, and the agents' two commands.
TIMED_COMMANDS = SEQ_COMMANDS | {"suite"}

# They act on their target and the source, never on ROOT.
ROOT_FREE_COMMANDS = {"install", "update", "flow-history", "release-notes", "version-check"}


def main():
    """The entry point: the handler of the command, whose int result (if any) is the exit code."""
    compat.utf8_stdio()
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        die(__doc__)
    problem = None if sys.argv[1] in ROOT_FREE_COMMANDS else root_drift()
    if problem:
        die(problem)
    start = time.monotonic()
    try:
        code = COMMANDS[sys.argv[1]](sys.argv[2:])
    finally:
        if sys.argv[1] in TIMED_COMMANDS:
            command_log.log_step(sys.argv[1], time.monotonic() - start)
    if isinstance(code, int):
        sys.exit(code)


if __name__ == "__main__":
    main()
