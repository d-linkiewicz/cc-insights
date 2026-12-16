import json
import re
import tempfile
import unittest
from pathlib import Path

from cc_insights import analyze
from cc_insights.schema import FIELDS, empty_week, to_json

FIXTURES = Path(__file__).parent / "fixtures" / "sessions"
WEEK = "2026-W51"


class ReadSessionsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.weeks = analyze.read_sessions(FIXTURES)
        cls.w = cls.weeks[WEEK]

    def test_counts_tools(self):
        self.assertEqual(self.w["tools"]["Bash"], 1)
        self.assertEqual(self.w["tools"]["Read"], 1)
        self.assertEqual(self.w["tools"]["Edit"], 1)
        self.assertEqual(self.w["tools"]["MCP"], 1)
        self.assertEqual(dict(self.w["mcp"]), {"demo-server": 1})

    def test_counts_commit(self):
        self.assertEqual(self.w["commits"], 1)
        self.assertEqual(self.w["bash"]["git"], 2)
        self.assertNotIn("cd", self.w["bash"])

    def test_counts_rejection(self):
        self.assertEqual(self.w["rejected"], 1)
        self.assertEqual(dict(self.w["tool_rejections"]), {"Edit": 1})

    def test_counts_errors_interrupts_compactions(self):
        self.assertEqual(self.w["errors"], 1)
        self.assertEqual(dict(self.w["tool_errors"]), {"Grep": 1})
        self.assertEqual(self.w["interrupts"], 1)
        self.assertEqual(self.w["compactions"], 1)

    def test_skips_broken_line(self):
        self.assertTrue(self.weeks)
        self.assertEqual(sum(self.w["heatmap"].values()), 2)
        self.assertTrue(all(re.fullmatch(r"[0-6]-\d{1,2}", k) for k in self.w["heatmap"]))

    def test_tokens_deduplicated_per_message(self):
        self.assertEqual(self.w["tokens"]["/srv/demo/webshop"], [130, 80, 1000])
        self.assertEqual(self.w["subagent_tokens"], 10)
        self.assertEqual(dict(self.w["models"]), {"claude-demo-1": 2, "claude-demo-2": 2})

    def test_sessions_cost_and_versions(self):
        self.assertEqual(self.w["sessions"], {"sess-a": 1, "sess-b": 3})
        self.assertEqual(self.w["cost"], 1.25)
        self.assertEqual(dict(self.w["cost_per_project"]), {"/srv/demo/webshop": 1.25})
        self.assertEqual(dict(self.w["versions"]), {"2.1.0": 1, "2.1.1": 1})
        self.assertEqual(self.w["longest_session"], [3, "/srv/demo/api", "2026-12-17"])
        self.assertEqual(dict(self.w["project_minutes"]), {"/srv/demo/webshop": 1, "/srv/demo/api": 3})

    def test_messages_lines_files(self):
        self.assertEqual(self.w["days"], {"2026-12-16", "2026-12-17"})
        self.assertEqual(self.w["chars"], 46)
        self.assertEqual(self.w["response_time"], 60)
        self.assertEqual(self.w["lines"]["/srv/demo/webshop"], [3, 2])
        self.assertEqual(dict(self.w["files"]), {"/srv/demo/webshop/cart.py": 2})
        self.assertEqual(dict(self.w["extensions"]), {".py": 2})

    def test_week_has_all_fields(self):
        self.assertEqual(set(self.w), set(FIELDS))

    def test_skips_unexpected_shapes(self):
        # session-odd.jsonl: valid JSON with odd shapes must not abort the run
        w = self.weeks["2026-W49"]
        self.assertEqual(sum(w["heatmap"].values()), 1)
        self.assertEqual(w["chars"], len("Show the open orders"))
        self.assertEqual(w["days"], {"2026-12-02"})
        self.assertEqual(w["cost"], 1.2)

    def test_missing_dir_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(analyze.read_sessions(Path(tmp) / "nope"), {})


class RepeatedErrorTest(unittest.TestCase):
    def test_same_failing_call_counts_as_repeated(self):
        lines = []
        for i in range(3):
            lines.append({"type": "assistant", "sessionId": "s", "cwd": "/srv/demo/x",
                          "timestamp": f"2026-12-16T09:0{i}:00Z",
                          "message": {"content": [{"type": "tool_use", "id": f"t{i}", "name": "Bash",
                                                   "input": {"command": "make test"}}]}})
            lines.append({"type": "user", "sessionId": "s", "toolUseResult": "e",
                          "timestamp": f"2026-12-16T09:0{i}:30Z",
                          "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}",
                                                   "is_error": True, "content": "exit 2"}]}})
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "s.jsonl").write_text("\n".join(json.dumps(x) for x in lines))
            week = analyze.read_sessions(Path(tmp))[WEEK]
        self.assertEqual(dict(week["repeated_errors"]), {"Bash: make test": 2})


class MergeTest(unittest.TestCase):
    def test_merge_keeps_larger_week(self):
        stored = to_json(empty_week())
        stored["tools"] = {"Read": 50}
        new = empty_week()
        new["tools"]["Read"] = 2
        with tempfile.TemporaryDirectory() as tmp:
            data_file = Path(tmp) / "weeks.json"
            data_file.write_text(json.dumps({WEEK: stored}))
            merged = analyze.merge({WEEK: new}, data_file)
            self.assertEqual(merged[WEEK]["tools"], {"Read": 50})
            self.assertEqual(json.loads(data_file.read_text())[WEEK]["tools"], {"Read": 50})

    def test_merge_replaces_smaller_week_and_sorts(self):
        stored = to_json(empty_week())
        stored["tools"] = {"Read": 1}
        new = empty_week()
        new["tools"]["Read"] = 5
        with tempfile.TemporaryDirectory() as tmp:
            data_file = Path(tmp) / "sub" / "weeks.json"
            data_file.parent.mkdir()
            data_file.write_text(json.dumps({WEEK: stored}))
            merged = analyze.merge({WEEK: new, "2026-W50": empty_week()}, data_file)
        self.assertEqual(merged[WEEK]["tools"], {"Read": 5})
        self.assertEqual(list(merged), ["2026-W50", WEEK])


class RunTest(unittest.TestCase):
    def test_run_writes_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_file = Path(tmp) / "out" / "weeks.json"
            result = analyze.run(FIXTURES, data_file)
            self.assertTrue(data_file.exists())
            stored = json.loads(data_file.read_text())
        self.assertIn(WEEK, result)
        self.assertTrue(all(re.fullmatch(r"\d{4}-W\d{2}", k) for k in stored))
        self.assertEqual(stored[WEEK]["days"], ["2026-12-16", "2026-12-17"])

    def test_run_missing_dir_prints_notice(self):
        import io
        from contextlib import redirect_stdout
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            with redirect_stdout(out):
                result = analyze.run(Path(tmp) / "nope", Path(tmp) / "weeks.json")
        self.assertEqual(result, {})
        self.assertIn("No session logs found", out.getvalue())


if __name__ == "__main__":
    unittest.main()
