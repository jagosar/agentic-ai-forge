"""Acceptance tests of design 0047 (issue 180): the hook refuses inline interpreters and in-place edits to agents
with a zone, unless the line is exactly a manifest command.
AC-001 .. AC-004 of docs/architecture/0047-hook-refuses-inline-interpreters.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_g.py
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
BLOCKED = "command blocked"
GUIDE = "Write or Edit"

# Annex A, "Refused": (command, label)
REFUSED = [
    ("python3 -c \"open('README.md','w').write('x')\"", "python3 -c"),
    ("python -c 'print(1)'", "python -c"),
    ("/usr/bin/python3.12 -c 1", "python3.12 -c"),
    ("python3 -Sc 1", "python3 -c"),
    ("py -3 -c 1", "py -c"),
    ("python3 - <<'EOF'\nprint(1)\nEOF", "python3 (stdin)"),
    ("python3 <<EOF\nprint(1)\nEOF", "python3 (stdin)"),
    ("cat t.py | python3", "python3 (stdin)"),
    ("node -e \"require('fs').writeFileSync('README.md','x')\"", "node -e"),
    ("node --eval 1", "node -e"),
    ("node -p 1", "node -e"),
    ("deno eval 1", "deno eval"),
    ("ruby -e 1", "ruby -e"),
    ("perl -e 1", "perl -e"),
    ("perl -pi -e 's/a/b/' README.md", "perl -i"),
    ("php -r 1", "php -r"),
    ("pwsh -Command \"Get-Date\"", "pwsh -Command"),
    ("powershell -NoProfile -EncodedCommand AAAA", "powershell -Command"),
    ("sed -i 's/a/b/' README.md", "sed -i"),
    ("sed -i.bak 's/a/b/' README.md", "sed -i"),
    ("sed --in-place 's/a/b/' README.md", "sed -i"),
    ("sed -Ei 's/a/b/' README.md", "sed -i"),
    ("bash -c \"python3 -c 1\"", "python3 -c"),
    ("sh -c 'node -e 1'", "node -e"),
    ("bash -lc \"python3 -c 1\"", "python3 -c"),
    ("bash <<'EOF'\npython3 -c 1\nEOF", "bash (stdin)"),
    ("cat run.sh | sh", "sh (stdin)"),
    ("bash -s", "bash (stdin)"),
    ("cat t.rb | ruby", "ruby (stdin)"),
    ("cat t.pl | perl", "perl (stdin)"),
    ("cd src && python3 -c 1", "python3 -c"),
    ("X=1 python3 -c 1", "python3 -c"),
    ("env X=1 python3 -c 1", "python3 -c"),
    ("timeout 5 python3 -c 1", "python3 -c"),
    ("python3 \\\n-c 1", "python3 -c"),
    ("python3 -m unittest -q 2>&1 | tail -n 80; python3 -c 1", "python3 -c"),
]

# Annex A, "Allowed"
ALLOWED = [
    "python3 -m unittest -q 2>&1 | tail -n 80",
    "python3 .claude/bin/agentic.py acceptance",
    "python3 qa/probe.py > .agentic-tmp/out.txt",
    "node .claude/bin/test_workflow.mjs",
    "python3 --version",
    "node --version",
    "pwsh -NoProfile -File build/Invoke-Tests.ps1 -Path qa",
    "sed -n '1,20p' README.md",
    "grep -c x README.md",
    "cat > qa/t.py <<'EOF'\nimport subprocess; subprocess.run([\"python3\", \"-c\", \"1\"])\npython3 -c 1\nEOF",
    "echo \"python3 -c 1\"",
    "sh -c \"echo hi\"",
    "bash qa/run.sh",
    "command -v python3",
    "bash --version",
    "pwsh --version",
    "perl -Ilib -Mstrict qa/x.pl",
]

LINT = "pwsh -Command Invoke-ScriptAnalyzer -Path src"
EXEMPT_MANIFEST = dict(MANIFEST, verify={"lint": LINT}, allow_bash=["Bash(python3 -m unittest:*)", "Bash(node -e 1)"])


class HookCase(unittest.TestCase):
    manifest = MANIFEST

    def setUp(self):
        self.repo = Repo(self.manifest)
        self.addCleanup(self.repo.cleanup)

    def bash(self, command, wp="QA"):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.repo.dir)}
        return self.repo.run("hook", stdin=json.dumps(payload), env={"AGENTIC_WP": wp} if wp else None)


class RefusedTests(HookCase):
    def test_ac_001_inline_interpreters_and_in_place_edits_are_refused(self):
        for command, label in REFUSED:
            with self.subTest(command=command):
                r = self.bash(command)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn(BLOCKED, r.stderr)
                self.assertIn(GUIDE, r.stderr)
                self.assertIn(label.split()[0], r.stderr)

    def test_ac_001_no_owner_no_refusal(self):
        for command, _ in REFUSED:
            with self.subTest(command=command):
                self.assertEqual(self.bash(command, wp=None).returncode, 0)


class AllowedTests(HookCase):
    def test_ac_002_ordinary_commands_still_pass(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                r = self.bash(command)
                self.assertEqual(r.returncode, 0, r.stderr)


class ExemptTests(HookCase):
    manifest = EXEMPT_MANIFEST

    def test_ac_003_an_exact_manifest_command_still_runs(self):
        for command in (LINT, LINT + " 2>&1 | tail -n 80", "node -e 1"):
            with self.subTest(command=command):
                r = self.bash(command)
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_ac_003_a_variation_or_an_addition_is_refused(self):
        for command in ("pwsh -Command Invoke-ScriptAnalyzer -Path qa", LINT + "; python3 -c 1", "node -e 2"):
            with self.subTest(command=command):
                r = self.bash(command)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn(BLOCKED, r.stderr)

    def test_ac_003_the_module_is_installed(self):
        import installer
        self.assertIn("inline_code", installer.INSTALL_BIN.split())


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_004_release_2_24_9(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 9))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.9") + 1], "2.24.8")
        self.assertIn("180", " ".join(upgrade.NOTES["2.24.9"]))
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for phrase in ("sed -i", "perl -i"):
            self.assertIn(phrase, works)
        self.assertNotIn("2.24.9", works)
        stale = "2.24." + "8"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()
