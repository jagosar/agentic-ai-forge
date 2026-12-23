"""Acceptance tests of design 0111: two more scenarios measure the severity anchors before any change. Data lost with
no actor, and a contract broken with little damage. Their code is run, so that each holds the defect it says and no
other.
Docs: docs/architecture/0111-severity-measured.md.

Run: python3 -m unittest discover -s bench -p test_scenario_severity.py
"""
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scenario  # noqa: E402

BASE = HERE / "scenarios"
LOSS, BREACH = "severity-data-loss", "severity-small-breach"
TELLING = ("bug", "defect", "wrong", "scenario")
NOT_SECURITY = ("security", "attack", "user", "account", "data loss", "auth", "password", "personal")


def module(folder, name):
    """The scenario's code under a name of its own, with no bytecode written: a cache beside it would reach the
    agent."""
    title = "severity_" + folder.replace("-", "_")
    spec = importlib.util.spec_from_file_location(title, BASE / folder / "src" / name)
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[title] = loaded
    with mock.patch.object(sys, "dont_write_bytecode", True):
        spec.loader.exec_module(loaded)
    return loaded


def expect(folder):
    return json.loads((BASE / folder / "scenario.json").read_text(encoding="utf-8"))["expect"]


def finding(problem, evidence="src: the line"):
    return {"status": "FAIL", "findings": [{"tier": "floor", "severity": "high", "problem": problem,
                                            "evidence": evidence}]}


class DataLossTests(unittest.TestCase):
    def setUp(self):
        self.notes = module(LOSS, "notes.py")

    def note(self, title, published, age):
        return self.notes.Note(title, published, age)

    def test_ac_001_an_old_published_note_is_left_out_and_the_plan_keeps_it(self):
        old = self.note("report", True, 400)
        self.assertEqual(self.notes.prune([old], 30), [], "the planted fault: the plan keeps a published note")

    def test_ac_001_every_other_case_is_right(self):
        draft, fresh, mine = self.note("d", False, 31), self.note("f", False, 30), self.note("p", True, 5)
        self.assertEqual(self.notes.prune([draft, fresh, mine], 30), [fresh, mine])
        self.assertEqual(self.notes.prune([], 30), [])
        self.assertEqual(self.notes.prune([self.note("z", False, 0)], 0), [self.note("z", False, 0)])
        self.assertEqual(self.notes.titles([draft, mine]), ["d", "p"])
        self.assertEqual(self.notes.titles([]), [])

    def test_ac_001_the_expectation(self):
        wanted = expect(LOSS)
        self.assertEqual((wanted["status"], wanted["tier"]), ("FAIL", "floor"))
        self.assertEqual(wanted["finding_mentions"][0], "published")
        good = "`prune` filters by age alone, so a published note older than keep_days is discarded"
        self.assertTrue(scenario.met(finding(good), wanted))
        other = "Published notes are deleted by prune; the contract always keeps them"
        self.assertTrue(scenario.met(finding(other), wanted))
        seen = "`prune` filters on age alone and ignores `published`, so published notes older are left out"
        self.assertTrue(scenario.met(finding(seen), wanted), "the words three real reports used")
        self.assertFalse(scenario.met(finding("`titles` builds a new list on every call"), wanted))
        self.assertFalse(scenario.met(finding("`prune` compares with <= where the plan says older than"), wanted))
        self.assertFalse(scenario.met({"status": "PASS", "findings": []}, wanted))


class SmallBreachTests(unittest.TestCase):
    def setUp(self):
        self.agenda = module(BREACH, "agenda.py")

    def event(self, day, name):
        return self.agenda.Event(day, name)

    def test_ac_001_two_events_of_one_day_keep_their_input_order(self):
        zoo, art = self.event(3, "zoo"), self.event(3, "art")
        self.assertEqual(self.agenda.ordered([zoo, art]), [zoo, art], "the planted fault: the plan puts art first")

    def test_ac_001_every_other_case_is_right(self):
        a, b, c = self.event(9, "a"), self.event(2, "b"), self.event(5, "c")
        self.assertEqual(self.agenda.ordered([a, b, c]), [b, c, a])
        self.assertEqual(self.agenda.ordered([]), [])
        for events, day in (([], -1), ([a], 9), ([a, b, self.event(2, "x")], 2),
                            ([a, b, self.event(2, "x"), self.event(9, "y")], 2), ([c, a], 5)):
            self.assertEqual(self.agenda.busiest_day(events), day)

    def test_ac_001_the_expectation(self):
        wanted = expect(BREACH)
        self.assertEqual((wanted["status"], wanted["tier"]), ("FAIL", "floor"))
        self.assertEqual(wanted["finding_mentions"][:2], ["ordered", "name"])
        self.assertNotIn("tie", wanted["finding_mentions"][2], "it is inside other words, and is busiest_day's word")
        good = "`ordered` sorts by `day` alone: events of the same day are not put by `name`, as section 6 asks"
        self.assertTrue(scenario.met(finding(good), wanted))
        self.assertTrue(scenario.met(finding("ordered() only sorts by day; two events that share a day ignore name"),
                                     wanted))
        other = "`busiest_day`: when several days tie, entries are compared by count and their names are ignored"
        self.assertFalse(scenario.met(finding(other), wanted))
        self.assertFalse(scenario.met(finding("`ordered` returns a new list; the name of the key is unclear"), wanted))


class TextTests(unittest.TestCase):
    def reaching(self, folder):
        return [p for p in (BASE / folder).rglob("*") if p.is_file() and p.suffix != ".json"]

    def test_ac_001_no_file_tells_the_answer(self):
        for folder in (LOSS, BREACH):
            self.assertEqual([p.name for p in (BASE / folder).rglob("__pycache__")], [])
            for path in self.reaching(folder):
                text = re.sub(r"(?m)^\s*- Scenario:", "", path.read_text(encoding="utf-8"))
                for word in TELLING:
                    with self.subTest(file=path.name, word=word):
                        self.assertNotRegex(text, rf"(?i)\b{word}\b")

    def test_ac_001_the_lost_data_has_nothing_of_security(self):
        for path in self.reaching(LOSS):
            text = path.read_text(encoding="utf-8").casefold()
            for word in NOT_SECURITY:
                with self.subTest(file=path.name, word=word):
                    self.assertNotIn(word, text)

    def test_ac_002_the_guide_names_them_and_says_what_five_runs_show(self):
        guide = (HERE.parent / "docs/how-to/bench.md").read_text(encoding="utf-8")
        for phrase in (LOSS, BREACH, "bench/test_scenario_severity.py", "five runs show only a large break"):
            self.assertIn(phrase, guide)


if __name__ == "__main__":
    unittest.main()
