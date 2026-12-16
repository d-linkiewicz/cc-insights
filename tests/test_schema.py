import json
import unittest
from datetime import date, datetime
from pathlib import Path

from cc_insights import paths
from cc_insights.schema import FIELDS, empty_week, to_json, week_key


class SchemaTest(unittest.TestCase):
    def test_fields_count_and_unique(self):
        self.assertEqual(len(FIELDS), 29)
        self.assertEqual(len(set(FIELDS)), 29)

    def test_empty_week_has_all_fields(self):
        self.assertEqual(set(empty_week()), set(FIELDS))

    def test_empty_week_is_fresh(self):
        a, b = empty_week(), empty_week()
        a["tools"]["Bash"] += 1
        self.assertEqual(b["tools"], {})

    def test_week_key_format(self):
        self.assertEqual(week_key(date(2026, 12, 16)), "2026-W51")

    def test_week_key_accepts_datetime(self):
        self.assertEqual(week_key(datetime(2026, 12, 16, 10, 30)), "2026-W51")

    def test_week_key_year_boundary(self):
        self.assertEqual(week_key(date(2027, 1, 1)), "2026-W53")

    def test_to_json_serializable(self):
        week = empty_week()
        week["days"].update({"2026-12-16", "2026-12-14"})
        week["tokens"]["model-a"][0] += 5
        week["lines"]["py"][1] += 3
        data = to_json(week)
        json.dumps(data)
        self.assertEqual(data["days"], ["2026-12-14", "2026-12-16"])
        self.assertEqual(data["tokens"], {"model-a": [5, 0, 0]})
        self.assertIs(type(data["tools"]), dict)


class PathsTest(unittest.TestCase):
    def test_defaults(self):
        home = Path.home()
        self.assertEqual(paths.DEFAULT_SESSIONS_DIR, home / ".claude" / "projects")
        self.assertEqual(paths.DEFAULT_DATA_FILE, home / ".local" / "share" / "cc-insights" / "weeks.json")
        self.assertEqual(paths.DEFAULT_OUTPUT, home / ".local" / "share" / "cc-insights" / "dashboard.html")


if __name__ == "__main__":
    unittest.main()
