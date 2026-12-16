import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from cc_insights.dashboard import build_data, render, streak
from cc_insights.schema import empty_week, to_json


def full_week(**changes) -> dict:
    week = to_json(empty_week())
    week.update({
        "tools": {"Bash": 3, "Read": 5},
        "heatmap": {"0-9": 4},
        "tokens": {"~/code/webshop": [100, 50, 300]},
        "sessions": {"s1": 30},
        "days": ["2026-12-14"],
        "chars": 400,
        "messages_per_day": {"2026-12-14": 4},
        "lines": {"~/code/webshop": [10, 2]},
        "cost": 1.5,
    })
    week.update(changes)
    return week


class DashboardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.out = self.tmp / "dashboard.html"

    def render_html(self, weeks, **kwargs) -> str:
        render(weeks, self.out, today=date(2026, 12, 16), **kwargs)
        return self.out.read_text(encoding="utf-8")

    def test_render_creates_html(self):
        html = self.render_html({"2026-W50": full_week(), "2026-W51": full_week()})
        self.assertIn("<html", html)
        self.assertNotIn("__DATA__", html)

    def test_empty_weeks_shows_notice(self):
        self.assertIn("No data yet", self.render_html({}))

    def test_old_week_without_new_fields(self):
        old = {"tools": {"Bash": 2}, "heatmap": {"1-10": 3}, "days": ["2026-12-08"]}
        data = build_data({"2026-W49": old, "2026-W50": old}, today=date(2026, 12, 16))
        self.assertIsNone(data["per_week"][0]["cost"])
        self.assertEqual(data["per_week"][0]["tools"], 2)
        self.assertIn("<html", self.render_html({"2026-W49": old, "2026-W50": old}))

    def test_script_tag_escaped(self):
        html = self.render_html({"2026-W51": full_week(files={"</script><b>x": 1})})
        self.assertNotIn("</script><b>", html)
        self.assertIn("\\u003c/script>\\u003cb>x", html)

    def test_html_comment_opener_escaped(self):
        html = self.render_html({"2026-W51": full_week(files={"<!--<script>": 1})})
        self.assertNotIn("<!--<script>", html)
        self.assertIn("\\u003c!--\\u003cscript>", html)

    def test_sample_banner(self):
        weeks = {"2026-W51": full_week()}
        self.assertIn("sample data", self.render_html(weeks, sample=True).lower())
        self.assertNotIn("sample data", self.render_html(weeks, sample=False).lower())

    def test_today_injectable(self):
        data = build_data({"2026-W50": full_week()}, today=date(2026, 12, 16))
        self.assertEqual(data["current_week"], "W51")
        self.assertEqual(data["weeks"], ["W50"])
        self.assertEqual(data["days"][-1]["name"], "12-16")

    def test_n_weeks_and_order(self):
        weeks = {k: full_week() for k in ["2027-W01", "2026-W52", "2026-W53", "2026-W51"]}
        data = build_data(weeks, n_weeks=3, today=date(2027, 1, 6))
        self.assertEqual(data["weeks"], ["W52", "W53", "W01"])

    def test_comparison_skips_current_week(self):
        weeks = {"2026-W49": full_week(), "2026-W50": full_week(), "2026-W51": full_week()}
        data = build_data(weeks, today=date(2026, 12, 16))
        self.assertEqual((data["comparison"]["previous"], data["comparison"]["last"]), ("W49", "W50"))

    def test_streak_uses_today(self):
        weeks = {"2026-W51": {"days": ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-10"]}}
        self.assertEqual(streak(weeks, date(2026, 12, 16)), (3, 3))
        self.assertEqual(streak(weeks, date(2026, 12, 17)), (3, 3))
        self.assertEqual(streak(weeks, date(2026, 12, 20)), (0, 3))

    def test_data_is_json_serializable(self):
        json.dumps(build_data({"2026-W51": full_week()}, today=date(2026, 12, 16)))


if __name__ == "__main__":
    unittest.main()
