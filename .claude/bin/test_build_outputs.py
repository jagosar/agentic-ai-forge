"""Unit tests of stage.is_build_output and the build-output globs of DEFAULT_IGNORE (design 0048, issue 183)."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage  # noqa: E402
from core import ignored  # noqa: E402


class IsBuildOutputTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="build-outputs-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        patcher = mock.patch.object(stage, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def put(self, rel, data, mode=0o644):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(mode)

    @unittest.skipIf(os.name == "nt", "the executable bit")
    def test_an_executable_binary_without_suffix_is_an_output(self):
        self.put("next/xmm-next", b"\x7fELF\x00\x01", 0o755)
        self.assertTrue(stage.is_build_output("next/xmm-next"))

    @unittest.skipIf(os.name == "nt", "the executable bit")
    def test_a_script_a_plain_binary_and_a_suffix_are_not(self):
        self.put("tools/run", b"#!/bin/sh\necho hi\n", 0o755)
        self.put("data/blob", b"\x00\x01", 0o644)
        self.put("data/exe-blob", b"\x00\x01", 0o755)
        self.put("src/tool.py", b"\x7fELF", 0o755)
        (self.root / "tools/link").symlink_to(self.root / "next")
        for rel in ("tools/run", "data/blob", "data/exe-blob", "src/tool.py", "tools/link"):
            with self.subTest(rel=rel):
                self.assertFalse(stage.is_build_output(rel))

    def test_every_native_magic_is_an_output(self):
        for n, magic in enumerate(stage.EXECUTABLE_MAGICS):
            with self.subTest(magic=magic):
                self.put(f"out/bin{n}", magic + b"\x00\x00", 0o755)
                self.assertTrue(stage.is_build_output(f"out/bin{n}"))

    def test_a_missing_file_or_a_folder_is_not(self):
        (self.root / "dir").mkdir()
        self.assertFalse(stage.is_build_output("missing"))
        self.assertFalse(stage.is_build_output("dir"))


class GlobTests(unittest.TestCase):
    def test_native_binaries_and_libraries_are_ignored(self):
        for rel in ("next/xmm-next.exe", "a.dll", "lib/x.so", "x.dylib", "obj/a.o", "a.obj", "libx.a", "x.lib"):
            with self.subTest(rel=rel):
                self.assertTrue(ignored(rel, stage.DEFAULT_IGNORE))
        for rel in ("src/a.py", "README.md", "bin/run.sh"):
            with self.subTest(rel=rel):
                self.assertFalse(ignored(rel, stage.DEFAULT_IGNORE))


if __name__ == "__main__":
    unittest.main()
