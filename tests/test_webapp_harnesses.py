import json
import unittest
from unittest import mock

from scripts import webapp_harnesses as harnesses


class TestFromText(unittest.TestCase):
    def test_parses_plain_json_object(self):
        result = harnesses.from_text('{"summary": "done", "files": ["a.stl"]}')
        self.assertEqual(result, {"summary": "done", "files": ["a.stl"]})

    def test_strips_markdown_fence(self):
        text = '```json\n{"summary": "done", "files": []}\n```'
        result = harnesses.from_text(text)
        self.assertEqual(result["summary"], "done")

    def test_finds_trailing_json_after_prose(self):
        text = 'Here is the result:\n{"summary": "ok", "files": []}'
        result = harnesses.from_text(text)
        self.assertEqual(result["summary"], "ok")

    def test_returns_none_without_summary_key(self):
        self.assertIsNone(harnesses.from_text('{"foo": "bar"}'))

    def test_returns_none_for_non_string_input(self):
        self.assertIsNone(harnesses.from_text(None))


class TestPiParseOutput(unittest.TestCase):
    def test_extracts_last_assistant_summary(self):
        lines = [
            json.dumps({"message": {"role": "assistant", "content": "not json"}}),
            json.dumps({
                "message": {
                    "role": "assistant",
                    "content": '{"summary": "done", "files": ["x.stl"]}',
                }
            }),
        ]
        result = harnesses._pi_parse_output("\n".join(lines))
        self.assertEqual(result, {"summary": "done", "files": ["x.stl"]})

    def test_returns_none_when_no_assistant_summary_found(self):
        result = harnesses._pi_parse_output("not json at all")
        self.assertIsNone(result)


class TestClaudeParseOutput(unittest.TestCase):
    def test_extracts_result_from_last_result_event(self):
        stdout = json.dumps([
            {"type": "other"},
            {"type": "result", "result": '{"summary": "done", "files": []}'},
        ])
        result = harnesses._claude_parse_output(stdout)
        self.assertEqual(result, {"summary": "done", "files": []})


class TestAgyParseOutput(unittest.TestCase):
    def test_extracts_response_field(self):
        stdout = json.dumps({"response": '{"summary": "done", "files": []}'})
        result = harnesses._agy_parse_output(stdout)
        self.assertEqual(result, {"summary": "done", "files": []})


class TestCursorAgentParseOutput(unittest.TestCase):
    def test_extracts_summary_from_plain_text_reply(self):
        stdout = 'Sure thing.\n{"summary": "done", "files": ["x.stl"]}\n'
        result = harnesses._cursor_agent_parse_output(stdout)
        self.assertEqual(result, {"summary": "done", "files": ["x.stl"]})

    def test_returns_none_when_no_summary_found(self):
        result = harnesses._cursor_agent_parse_output("Authentication required.")
        self.assertIsNone(result)


class TestBuildCmd(unittest.TestCase):
    def test_pi_build_cmd_includes_provider_and_model(self):
        cmd = harnesses._pi_build_cmd("pi", "do the thing")
        self.assertIn("pi", cmd)
        self.assertIn("--provider", cmd)
        self.assertIn(harnesses.PI_PROVIDER, cmd)
        self.assertEqual(cmd[-1], "do the thing")

    def test_claude_build_cmd_includes_skip_permissions(self):
        cmd = harnesses._claude_build_cmd("claude", "do the thing")
        self.assertIn("--dangerously-skip-permissions", cmd)
        self.assertIn("do the thing", cmd)

    def test_agy_build_cmd_attaches_prompt_to_p_flag(self):
        cmd = harnesses._agy_build_cmd("agy", "do the thing")
        self.assertIn("-p=do the thing", cmd)

    def test_cursor_agent_build_cmd_includes_headless_flags(self):
        cmd = harnesses._cursor_agent_build_cmd("cursor-agent", "do the thing")
        self.assertIn("-p", cmd)
        self.assertIn("--force", cmd)
        self.assertIn("--trust", cmd)
        self.assertEqual(cmd[-1], "do the thing")


class TestDiscoverHarnesses(unittest.TestCase):
    def test_reports_all_registered_harnesses(self):
        with mock.patch.object(harnesses, "_is_available", return_value=True):
            found = harnesses.discover_harnesses()
        ids = {h["id"] for h in found}
        self.assertEqual(ids, {"pi", "claude", "agy", "cursor-agent"})
        self.assertTrue(all(h["available"] for h in found))

    def test_reports_unavailable_when_not_on_path(self):
        with mock.patch.object(harnesses, "_is_available", return_value=False):
            found = harnesses.discover_harnesses()
        self.assertTrue(all(not h["available"] for h in found))


class TestGetHarness(unittest.TestCase):
    def test_returns_matching_harness(self):
        self.assertEqual(harnesses.get_harness("claude").id, "claude")

    def test_returns_none_for_unknown_id(self):
        self.assertIsNone(harnesses.get_harness("nonexistent"))


if __name__ == "__main__":
    unittest.main()
