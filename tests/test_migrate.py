import unittest

from cc_insights.migrate import KEY_MAP, convert, week_key
from cc_insights.schema import FIELDS


class MigrateTest(unittest.TestCase):
    def test_key_map_covers_schema(self):
        self.assertEqual(sorted(KEY_MAP.values()), sorted(FIELDS))

    def test_convert_keys(self):
        old = {"2026-KW50": {
            "sitzungen": {"s1": 30},
            "kosten": 1.5,
            "tage": ["2026-12-14"],
            "heatmap": {"0-9": 4},
            "laengste": [30, "~/code/webshop", "2026-12-14"],
            "kosten_projekt": {"~/code/webshop": 1.5},
        }}
        self.assertEqual(convert(old), {"2026-W50": {
            "sessions": {"s1": 30},
            "cost": 1.5,
            "days": ["2026-12-14"],
            "heatmap": {"0-9": 4},
            "longest_session": [30, "~/code/webshop", "2026-12-14"],
            "cost_per_project": {"~/code/webshop": 1.5},
        }})

    def test_convert_unknown_key_kept(self):
        self.assertEqual(convert({"2026-KW01": {"neu": 7, "fehler": 2}}),
                         {"2026-W01": {"neu": 7, "errors": 2}})

    def test_week_keys_sorted_across_years(self):
        result = convert({"2027-KW01": {}, "2026-KW53": {}})
        self.assertEqual(list(result), ["2026-W53", "2027-W01"])

    def test_week_key_other_format_kept(self):
        self.assertEqual(week_key("2026-W50"), "2026-W50")
        self.assertEqual(week_key("misc"), "misc")
