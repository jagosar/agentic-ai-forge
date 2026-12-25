"""The release checks every release shares, once (design 0067, issue 224): the notes' order, no version pinned in the
docs and no stale version pinned in a test. Each release's own checks (the issues its note names, the doc text it
asserts) stay in its cycle's test file.

Run: python3 -m unittest discover -s .claude/bin -p test_releases.py
"""
import re
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
ADJACENT_FROM = (2, 16, 1)  # the version before 2.16.0 is in upgrade_notes_old, which test_cycle_zzp lists
PINNED_FROM = (2, 12, 0)  # the docs may name older versions (1.1.4 names an old baseline format)
PIN_RE = re.compile(r'"(\d+\.\d+\.\d+)"')


def version(text):
    return tuple(int(n) for n in text.split("."))


def newest(keys):
    return max(keys, key=version)


def notes_out_of_order(keys):
    """The problems of the notes' tail, from the newest key to the end: not strictly descending, or, from
    ADJACENT_FROM upward, a key not directly above its predecessor (a dropped note). A new major follows any version of
    the major before it (design 0096)."""
    tail = keys[keys.index(newest(keys)):]
    problems = []
    for above, below in zip(tail, tail[1:]):
        a, b = version(above), version(below)
        if b >= a:
            problems.append(f"{below} is listed below {above}")
        elif a >= ADJACENT_FROM and (b != (*a[:2], a[2] - 1) if a[2] else b[:2] != (a[0], a[1] - 1) if a[1]
                                     else b[0] != a[0] - 1):
            problems.append(f"{below} is not the release directly before {above}")
    return problems


def pinned_versions(doc_text, keys):
    """The notes' versions from PINNED_FROM upward that the docs name."""
    return [k for k in keys if version(k) >= PINNED_FROM and k in doc_text]


def stale_pins(texts_by_file, current):
    """The `plugin[` lines of the tests that pin a version older than the current one."""
    return [f"{name}: {line.strip()}" for name, text in texts_by_file.items() for line in text.splitlines()
            if "plugin[" in line and any(version(v) < version(current) for v in PIN_RE.findall(line))]


class CheckTests(unittest.TestCase):
    """The checks themselves, on crafted inputs: versions are never written whole, so no bump makes them stale."""
    OLD = "2.13." + "5"
    KEYS = ["1.1.0", "2.14." + "1", "2.14." + "0", "2.13." + "0", "2.12." + "0", "2.2." + "0"]

    def test_the_notes_order(self):
        self.assertEqual(notes_out_of_order(self.KEYS), [])
        swapped = self.KEYS[:2] + [self.KEYS[3], self.KEYS[2]] + self.KEYS[4:]
        self.assertTrue(notes_out_of_order(swapped))

    def test_a_new_major_follows_any_version_of_the_major_before_it(self):
        base = "2.41." + "0"
        self.assertEqual(notes_out_of_order(["3.0." + "0", "2.41." + "3"]), [])
        for skipped in ("4.0." + "0", "2.43." + "0"):
            self.assertEqual(len(notes_out_of_order([skipped, base])), 1, skipped)

    def test_a_dropped_note(self):
        keys = ["2.24." + "6", "2.24." + "4", "2.24." + "3"]
        self.assertEqual(len(notes_out_of_order(keys)), 1)

    def test_a_version_in_the_docs(self):
        for doc in (f"released in {self.KEYS[1]}", f"since {self.OLD}"):
            with self.subTest(doc=doc):
                self.assertTrue(pinned_versions(doc, self.KEYS + [self.OLD]))
        self.assertEqual(pinned_versions("a baseline saved before 1.1." + "4", ["1.1." + "4"]), [])

    def test_a_stale_pin(self):
        line = 'self.assertEqual(plugin["version"], "' + self.OLD + '")'
        self.assertTrue(stale_pins({"t.py": line}, self.KEYS[1]))
        self.assertEqual(stale_pins({"t.py": line.replace(self.OLD, self.KEYS[1])}, self.KEYS[1]), [])


@FLOW_REPO_ONLY  # it reads this repository's notes, docs and tests
class RepositoryTests(unittest.TestCase):
    def setUp(self):
        import upgrade
        self.keys = list(upgrade.NOTES)

    def test_the_notes_are_in_order(self):
        self.assertEqual(notes_out_of_order(self.keys), [])

    def test_the_docs_pin_no_version(self):
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertEqual(pinned_versions(works, self.keys), [])

    def test_no_test_pins_a_stale_version(self):
        texts = {p.name: p.read_text(encoding="utf-8") for p in sorted(BIN.glob("test_*.py"))
                 if p.name != Path(__file__).name}
        self.assertEqual(stale_pins(texts, newest(self.keys)), [])


if __name__ == "__main__":
    unittest.main()
