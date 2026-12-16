import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from cc_insights.dashboard import build_data, render
from cc_insights.sample_data import generate
from cc_insights.schema import FIELDS, week_key

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from privacy_scan import scan  # noqa: E402

TODAY = date(2026, 12, 16)


class SampleDataTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_all_fields_present(self):
        for week in generate(TODAY).values():
            self.assertEqual(set(week), set(FIELDS))

    def test_deterministic(self):
        self.assertEqual(json.dumps(generate(TODAY)), json.dumps(generate(TODAY)))
        self.assertNotEqual(json.dumps(generate(TODAY)), json.dumps(generate(TODAY, seed=7)))

    def test_weeks_end_before_today(self):
        weeks = generate(TODAY, n_weeks=6)
        self.assertEqual(len(weeks), 6)
        self.assertEqual(sorted(weeks)[-1], week_key(TODAY))
        days = [d for w in weeks.values() for d in w["days"]]
        self.assertLessEqual(max(days), TODAY.isoformat())

    def test_year_boundary_order(self):
        keys = list(generate(date(2027, 1, 13)))
        self.assertEqual(keys, sorted(keys))
        self.assertLess(keys.index("2026-W53"), keys.index("2027-W01"))

    def test_streak_runs_across_year_boundary(self):
        today = date(2027, 1, 13)
        self.assertGreaterEqual(build_data(generate(today), today=today)["streak"]["current"], 5)

    def test_replies_at_least_tool_calls(self):
        for week in generate(TODAY).values():
            self.assertGreaterEqual(sum(week["models"].values()), sum(week["tools"].values()))

    def test_no_private_paths(self):
        (self.tmp / "sample.json").write_text(json.dumps(generate(TODAY)), encoding="utf-8")
        self.assertEqual(scan(self.tmp), [])

    def test_not_empty(self):
        for week in generate(TODAY).values():
            self.assertGreater(sum(week["tools"].values()), 0)
            self.assertGreater(week["cost"], 0)

    def test_dashboard_renders_sample(self):
        out = render(generate(TODAY), self.tmp / "i.html", sample=True, today=TODAY)
        self.assertIn("Sample data", out.read_text(encoding="utf-8"))

    def test_every_chart_populated(self):
        data = build_data(generate(TODAY), today=TODAY)
        for key in ("bash", "extensions", "files", "models", "projects", "skills", "mcp", "project_hours",
                    "lines_per_project", "error_rate", "rejected_tools", "repeated_errors",
                    "cost_per_project", "versions", "tool_stack"):
            self.assertTrue(data[key], key)
        self.assertIsNotNone(data["comparison"])
        self.assertIsNotNone(data["longest_session"])
        self.assertGreaterEqual(sum(1 for d in data["days"] if d["value"]), 20)
        self.assertGreaterEqual(data["streak"]["current"], 5)


if __name__ == "__main__":
    unittest.main()
