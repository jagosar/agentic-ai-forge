"""The scope of a scoped verification, and the checks of the manifest's scoped_until_final (designs 0063 and 0097).

A scoped verify runs, after a fix, the tests of the packages it touched. With scoped_until_final (issue 326) those stand
for the whole project until the run's end, where one full verification decides: so they cover, too, every package that
depends on the fixed ones.
"""
import json

import compat
import path_forms
from core import FILES_TOKEN, ROOT, STATE, TEST_PATH_RE, at_entity, owns, qa_entity, source_files, wps

UNNAMED = ("acceptance: these lines name no file of a package or of a test zone; the files listed, but for those "
           "in `old`, are the ones this run wrote, one of which may break what the failing test checks")


def dependents(manifest, ids):
    """The ids and every package that depends on one of them, directly or not, sorted."""
    found, table = set(ids), wps(manifest)
    grew = True
    while grew:
        more = {wid for wid, wp in table.items() if found & set(wp.get("depends_on") or [])} - found
        found, grew = found | more, bool(more)
    return sorted(found)


def scope_of(manifest, scope):
    """The packages a verify asked for `scope` covers; None when it is a full one (no scope, or no scoped_tests)."""
    if not scope or not manifest.get("scoped_tests"):
        return None
    return dependents(manifest, scope) if manifest.get("scoped_until_final") is True else sorted(set(scope))


def until_final_errors(manifest):
    value = manifest.get("scoped_until_final", False)
    if not isinstance(value, bool):
        return ["scoped_until_final: must be true or false."]
    if value and not manifest.get("scoped_tests"):
        return ["scoped_until_final: needs scoped_tests, or there is nothing to run after a fix."]
    return []


def until_final_warnings(manifest):
    acceptance = at_entity(manifest)
    if manifest.get("scoped_until_final") is not True or not acceptance["command"] or acceptance.get("files_command"):
        return []
    return ["scoped_until_final without acceptance.files_command: the whole acceptance command runs after each fix; "
            "with files_command, only this run's acceptance files do"]


def scoped_selection(manifest, wps_ids, previous=None):
    """(tests, acceptance) of a scoped verify (design 0063): the test files the packages own and those the last
    verify's tests phase names in its failures; this run's acceptance files when files_command is set."""
    from verification import FINDING_PATH_RE  # verification imports this module: a lazy import breaks the cycle
    owned = [f for wid, wp in wps(manifest).items() if wid in wps_ids for f in wp.get("files", [])]
    tests = {f for f in source_files() if TEST_PATH_RE.search(f) and any(owns(o, f) for o in owned)}
    if previous is None:
        try:
            previous = json.loads((STATE / "runs" / "verify.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            previous = {}
    phase = next((p for p in (previous or {}).get("phases") or [] if isinstance(p, dict) and p.get("name") == "tests"),
                 {})
    zones = at_entity(manifest)["files"] + qa_entity(manifest)["files"]
    for line in phase.get("new_failures") or phase.get("failing_lines") or []:
        text = path_forms.whole(str(line), path_forms.owned(manifest))
        tests |= {m.group(0) for m in FINDING_PATH_RE.finditer(text) if TEST_PATH_RE.search(m.group(0))
                  and (ROOT / m.group(0)).is_file() and not any(owns(z, m.group(0)) for z in zones)}
    acceptance = []
    if at_entity(manifest).get("files_command"):
        import stage  # stage imports verification: a lazy import breaks the cycle
        acceptance = stage.run_files(manifest)
    return sorted(tests), acceptance


def scope_argv(template, files):
    """The command `template` with {files} replaced by `files`, each an argument of its own."""
    argv = []
    for token in compat.split(template):
        argv += list(files) if token == FILES_TOKEN else [token]
    return argv


def run_tests_suspected(manifest, phases):
    """at_suspects of an acceptance failure nobody was blamed for (design 0116, issue 359): the acceptance files this
    run wrote, since an older test over every test file may fail because of one of them. {} when acceptance does not
    block, was cut by time or names no failure, or the run wrote none."""
    lines = next((p.get("failing_lines") for p in phases if p["name"] == "acceptance" and p.get("status") == "fails"
                  and not p.get("timed_out")), None)
    if not lines:
        return {}
    import stage  # stage imports verification: a lazy import breaks the cycle
    files = stage.run_files(manifest)
    return {"phases": ["acceptance"], "files": files, "lines": [f"acceptance: {x}" for x in lines] + [UNNAMED]} \
        if files else {}
