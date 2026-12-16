import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from privacy_scan import scan  # noqa: E402


class PrivacyScanTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        patcher = mock.patch.dict(os.environ, {}, clear=False)
        patcher.start()
        os.environ.pop("CC_INSIGHTS_PRIVATE_PATTERNS", None)
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_finds_home_path(self):
        self.write("a.txt", "see /Users/someone/x here\n")
        self.assertEqual(len(scan(self.root)), 1)

    def test_finds_desktop_path(self):
        self.write("a.txt", "cd ~/Desktop/foo\n")
        self.assertEqual(len(scan(self.root)), 1)

    def test_ignores_clean_file(self):
        self.write("a.txt", "cd ~/code/webshop\n")
        self.assertEqual(scan(self.root), [])

    def test_skips_git_dir(self):
        self.write(".git/config", "path = /Users/someone/x\n")
        self.assertEqual(scan(self.root), [])

    def test_skips_pycache_dir(self):
        self.write("pkg/__pycache__/m.pyc", "/Users/someone/x\n")
        self.assertEqual(scan(self.root), [])

    def test_extra_patterns_from_env(self):
        self.write("a.txt", "project secret-thing lives here\n")
        self.assertEqual(scan(self.root), [])
        os.environ["CC_INSIGHTS_PRIVATE_PATTERNS"] = "foo, secret-thing ,"
        hits = scan(self.root)
        self.assertEqual(len(hits), 1)
        self.assertIn("a.txt:1: secret-thing", hits[0])


if __name__ == "__main__":
    unittest.main()
