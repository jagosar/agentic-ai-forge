"""Dated validate rules (design 0079, issue 259): a plan records in `flow_version` the flow version that wrote it, and a
rule added after that version only warns for that plan, so an upgrade never turns an approved plan invalid. A plan
without the key predates it, and is treated as written before every dated rule. It imports only upgrade and the standard
library; pins_scan imports it.
"""
import json
import re

from upgrade import version_key

# The validate rules that can refuse an older plan.
RULES_SINCE = {"pins": "2.28.0", "reach": "2.29.0", "sections": "2.32.0", "commands": "2.47.0"}
NO_VERSION = ("the plan has no flow_version: rules added since it was written only warn; /architect writes it from "
              "`agentic.py stack`")


def written_before(manifest, rule):
    """The plan's flow_version is missing, or older than the version that added the rule. A value that is not a
    version is not older: version_errors refuses it, and the rule keeps its errors."""
    if "flow_version" not in manifest:
        return True
    written = _version(manifest["flow_version"])
    return written is not None and written < version_key(RULES_SINCE[rule])


def _version(value):
    return version_key(value) if isinstance(value, str) else None


def version_errors(manifest):
    """flow_version, when given, must be a version; reach, when given, must be well formed (design 0083)."""
    errors = []
    if "flow_version" in manifest and _version(manifest["flow_version"]) is None:
        errors.append("flow_version: must be a version such as 2.28.1.")
    reach = manifest.get("reach", [])
    if not isinstance(reach, list) or not all(isinstance(r, dict) and all(isinstance(r.get(k), str) and r[k].strip()
                                                                          for k in REACH_KEYS) for r in reach):
        errors.append('reach: a list of {"ac", "file", "reason"}, each a non-empty string.')
    elif not written_before(manifest, "sections") and any(_placeholder(r["reason"]) for r in reach):
        unwritten = next(r["ac"] for r in reach if _placeholder(r["reason"]))
        errors.append(f"reach: write the reason of {unwritten}: how its test tolerates the missing file.")
    return errors


REACH_KEYS = ("ac", "file", "reason")
PLACEHOLDER = "<write how its test tolerates {file} missing until wave {wave}>"  # design 0088: validate refuses it
REACH_RE = re.compile(r"^(AC-\d+) \(.*?\) names (\S+), a file of \S+ in wave (\d+)")
REACH_HOW = (" (declare in the manifest's reach how its test tolerates the missing file, or move the criterion or the "
             "package to the right wave)")


def _placeholder(reason):
    text = reason.strip()
    return text.startswith("<") and text.endswith(">")


def _reach_key(finding):
    m = REACH_RE.match(finding)
    return (m.group(1), m.group(2)) if m else None


def reach_entries(findings):
    """Design 0088 (issue 281): the reach line to paste into the manifest for these wave-reach findings, each with a
    placeholder reason that validate refuses until the architect writes how the test tolerates the missing file."""
    found = [REACH_RE.match(f) for f in findings]
    entries = [{"ac": m.group(1), "file": m.group(2),
                "reason": PLACEHOLDER.format(file=m.group(2), wave=m.group(3))}
               for m in found if m]
    return f'"reach": {json.dumps(entries)}' if entries else ""


def reach_findings(manifest, findings):
    """Design 0083 (issue 265): the wave-reach findings of validate, as (errors, warnings). A finding the plan
    declares in reach is neither; for a plan written before the rule, the others warn, as before."""
    declared = {(r.get("ac"), r.get("file")) for r in manifest.get("reach") or [] if isinstance(r, dict)}
    left = [f for f in findings if _reach_key(f) not in declared]
    if written_before(manifest, "reach"):
        return [], left
    return [f + REACH_HOW for f in left], []


def dated_findings(manifest, rule, findings):
    """(errors, warnings): a dated rule's findings are errors unless the plan was written before the rule."""
    return ([], list(findings)) if written_before(manifest, rule) else (list(findings), [])
