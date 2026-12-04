"""Unit tests of shell_writes.write_targets beyond the cases of design 0041's Annex A."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shell_writes import write_targets  # noqa: E402


class WriteTargetsTests(unittest.TestCase):
    def test_successive_relative_cds_add_up(self):
        self.assertEqual(write_targets("cd a && cd b && echo x > c.txt"), ["a/b/c.txt"])

    def test_an_absolute_cd_replaces_the_prefix(self):
        self.assertEqual(write_targets("cd a && cd /tmp && echo x > c.txt"), ["/tmp/c.txt"])

    def test_an_unresolvable_cd_ends_the_collection(self):
        self.assertEqual(write_targets("echo x > a.txt && cd $HOME && echo y > b.txt"), ["a.txt"])

    def test_an_absolute_target_ignores_the_prefix(self):
        self.assertEqual(write_targets("cd qa && echo x > /tmp/r.txt"), ["/tmp/r.txt"])

    def test_copy_item_takes_its_second_positional_argument(self):
        self.assertEqual(write_targets("Copy-Item a.ps1 qa/a.ps1"), ["qa/a.ps1"])

    def test_a_switch_does_not_swallow_the_path(self):
        self.assertEqual(write_targets("Out-File -Force out.txt"), ["out.txt"])

    def test_set_location_with_path_parameter(self):
        self.assertEqual(write_targets("Set-Location -Path qa; Set-Content t.ps1 x"), ["qa/t.ps1"])

    def test_a_windows_path_keeps_its_folders(self):
        self.assertEqual(write_targets("echo x > qa\\sub\\r.xml"), ["qa/sub/r.xml"])

    def test_append_both_streams_redirection(self):
        self.assertEqual(write_targets("make &> build.log"), ["build.log"])

    def test_a_read_only_command_writes_nothing(self):
        self.assertEqual(write_targets("grep -rn 'a > b' src | head -n 5"), [])

    def test_cp_with_one_argument_writes_nothing(self):
        self.assertEqual(write_targets("cp --help"), [])


if __name__ == "__main__":
    unittest.main()
