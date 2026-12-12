"""Dated validate rules (design 0079, issue 259): a plan records in `flow_version` the flow version that wrote it, and a
rule added after that version only warns for that plan, so an upgrade never turns an approved plan invalid. A plan
without the key predates it, and is treated as written before every dated rule. It imports only upgrade and the standard
library; pins_scan imports it.
"""
from upgrade import version_key

RULES_SINCE = {"pins": "2.28.0"}  # the validate rules that can refuse a plan approved before them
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
    """flow_version, when given, must be a version."""
    if "flow_version" in manifest and _version(manifest["flow_version"]) is None:
        return ["flow_version: must be a version such as 2.28.1."]
    return []
