import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cc_insights.cli import main


def quiet(argv):
    """Run main() without printing; return (exit code, stdout)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = main(argv)
    return code, out.getvalue()


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    @mock.patch("webbrowser.open")
    def test_cli_demo(self, browser):
        out = self.tmp / "i.html"
        code, text = quiet(["demo", "--out", str(out), "--today", "2026-12-16"])
        self.assertEqual(code, 0)
        self.assertTrue(out.exists())
        self.assertIn(str(out), text)
        browser.assert_not_called()

    @mock.patch("webbrowser.open")
    def test_cli_demo_open(self, browser):
        out = self.tmp / "i.html"
        quiet(["demo", "--out", str(out), "--today", "2026-12-16", "--open"])
        browser.assert_called_once_with(out.resolve().as_uri())

    def test_cli_bad_date(self):
        with self.assertRaises(SystemExit) as raised:
            quiet(["demo", "--out", str(self.tmp / "i.html"), "--today", "16.12.2026"])
        self.assertEqual(raised.exception.code, 2)

    def test_cli_analyze_empty(self):
        sessions = self.tmp / "sessions"
        sessions.mkdir()
        data = self.tmp / "weeks.json"
        code, _ = quiet(["analyze", "--sessions-dir", str(sessions), "--data-file", str(data)])
        self.assertEqual(code, 0)

    @mock.patch("webbrowser.open")
    def test_cli_dashboard_missing_data(self, browser):
        out = self.tmp / "d.html"
        code, _ = quiet(["dashboard", "--data-file", str(self.tmp / "none.json"), "--out", str(out),
                         "--no-open"])
        self.assertEqual(code, 0)
        self.assertIn("No data yet", out.read_text(encoding="utf-8"))
        browser.assert_not_called()

    @mock.patch("webbrowser.open")
    def test_cli_dashboard_opens(self, browser):
        out = self.tmp / "d.html"
        quiet(["dashboard", "--data-file", str(self.tmp / "none.json"), "--out", str(out)])
        browser.assert_called_once_with(out.resolve().as_uri())

    def test_migrate_writes_target(self):
        old = self.tmp / "old.json"
        old.write_text(json.dumps({"2026-KW50": {"kosten": 1.5}}), encoding="utf-8")
        target = self.tmp / "new" / "weeks.json"
        code, _ = quiet(["migrate", str(old), "--data-file", str(target)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"2026-W50": {"cost": 1.5}})

    def test_migrate_refuses_overwrite(self):
        old = self.tmp / "old.json"
        old.write_text(json.dumps({"2026-KW50": {"kosten": 1.5}}), encoding="utf-8")
        target = self.tmp / "weeks.json"
        target.write_text("{}", encoding="utf-8")
        code, _ = quiet(["migrate", str(old), "--data-file", str(target)])
        self.assertNotEqual(code, 0)
        self.assertEqual(target.read_text(encoding="utf-8"), "{}")
        code, _ = quiet(["migrate", str(old), "--data-file", str(target), "--force"])
        self.assertEqual(code, 0)
        self.assertIn("2026-W50", target.read_text(encoding="utf-8"))

    def test_migrate_bad_input_file(self):
        target = self.tmp / "weeks.json"
        code, _ = quiet(["migrate", str(self.tmp / "missing.json"), "--data-file", str(target)])
        self.assertEqual(code, 1)
        broken = self.tmp / "broken.json"
        broken.write_text("{not json", encoding="utf-8")
        code, _ = quiet(["migrate", str(broken), "--data-file", str(target)])
        self.assertEqual(code, 1)
        self.assertFalse(target.exists())

    def test_python_m_help(self):
        result = subprocess.run([sys.executable, "-m", "cc_insights", "--help"],
                                capture_output=True, text=True, cwd=Path(__file__).parent.parent)
        self.assertEqual(result.returncode, 0)
        self.assertIn("demo", result.stdout)
