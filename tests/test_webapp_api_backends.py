import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import webapp_api_backends as backends


class TestBackendConfigStorage(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        config_dir = Path(self._tmpdir.name)
        backends_file = config_dir / "ai-backends.json"
        dir_patcher = mock.patch.object(backends, "CONFIG_DIR", config_dir)
        file_patcher = mock.patch.object(backends, "BACKENDS_FILE", backends_file)
        dir_patcher.start()
        file_patcher.start()
        self.addCleanup(dir_patcher.stop)
        self.addCleanup(file_patcher.stop)
        self.backends_file = backends_file

    def test_load_backends_creates_empty_file_when_missing(self):
        self.assertEqual(backends.load_backends(), [])
        self.assertTrue(self.backends_file.exists())

    def test_upsert_then_load_round_trips(self):
        backend = {
            "id": "a1", "type": "anthropic", "label": "Test",
            "api_key": "sk-123", "model": "claude-sonnet-5",
        }
        backends.upsert_backend(backend)
        self.assertEqual(backends.load_backends(), [backend])

    def test_upsert_replaces_existing_id(self):
        backends.upsert_backend({"id": "a1", "type": "anthropic", "label": "First", "api_key": "k1"})
        backends.upsert_backend({"id": "a1", "type": "anthropic", "label": "Second", "api_key": "k2"})
        loaded = backends.load_backends()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0]["label"], "Second")

    def test_list_backends_redacted_hides_api_key(self):
        backends.upsert_backend({"id": "a1", "type": "anthropic", "label": "Test", "api_key": "sk-123"})
        redacted = backends.list_backends_redacted()
        self.assertNotIn("api_key", redacted[0])
        self.assertTrue(redacted[0]["configured"])

    def test_delete_backend_removes_entry(self):
        backends.upsert_backend({"id": "a1", "type": "anthropic", "label": "Test", "api_key": "sk-123"})
        remaining = backends.delete_backend("a1")
        self.assertEqual(remaining, [])

    def test_load_backends_ignores_malformed_json(self):
        self.backends_file.parent.mkdir(parents=True, exist_ok=True)
        self.backends_file.write_text("not json")
        self.assertEqual(backends.load_backends(), [])

    def test_load_backends_drops_entries_with_invalid_type(self):
        self.backends_file.parent.mkdir(parents=True, exist_ok=True)
        self.backends_file.write_text('[{"id": "x", "type": "bogus", "api_key": "k"}]')
        self.assertEqual(backends.load_backends(), [])

    def test_get_backend_returns_none_for_unknown_id(self):
        self.assertIsNone(backends.get_backend("nonexistent"))


class TestExecuteTool(unittest.TestCase):
    def test_unknown_tool_returns_error_string(self):
        result = backends._execute_tool("nope", {}, Path("/tmp"))
        self.assertIn("unknown tool", result)

    def test_read_file_blocks_path_traversal(self):
        result = backends._tool_read_file("../../etc/passwd", Path("/tmp/some/repo"))
        self.assertIn("escapes repo root", result)


class TestAnthropicLoop(unittest.TestCase):
    def test_immediate_final_json_response(self):
        response = {"content": [{"type": "text", "text": '{"summary": "done", "files": []}'}]}
        with mock.patch.object(backends, "_post_json", return_value=response):
            summary, files, log = backends.run_api_backend(
                {"type": "anthropic", "api_key": "k", "model": "claude-sonnet-5"},
                "system prompt", "do the thing", Path("/tmp"),
            )
        self.assertEqual(summary, "done")
        self.assertEqual(files, [])

    def test_one_round_of_tool_use_before_final_json(self):
        tool_call_response = {
            "content": [
                {"type": "tool_use", "id": "t1", "name": "bash_execute", "input": {"command": "echo hi"}},
            ]
        }
        final_response = {"content": [{"type": "text", "text": '{"summary": "done", "files": ["a.stl"]}'}]}
        with mock.patch.object(backends, "_post_json", side_effect=[tool_call_response, final_response]), \
             mock.patch.object(backends, "_execute_tool", return_value="hi\n") as exec_mock:
            summary, files, log = backends.run_api_backend(
                {"type": "anthropic", "api_key": "k"}, "system", "prompt", Path("/tmp"),
            )
        self.assertEqual(summary, "done")
        self.assertEqual(files, ["a.stl"])
        exec_mock.assert_called_once_with("bash_execute", {"command": "echo hi"}, Path("/tmp"))

    def test_iteration_cap_exceeded_returns_failure_message(self):
        tool_call_response = {
            "content": [
                {"type": "tool_use", "id": "t1", "name": "bash_execute", "input": {"command": "echo hi"}},
            ]
        }
        with mock.patch.object(backends, "_post_json", return_value=tool_call_response), \
             mock.patch.object(backends, "_execute_tool", return_value="hi\n"):
            summary, files, log = backends.run_api_backend(
                {"type": "anthropic", "api_key": "k"}, "system", "prompt", Path("/tmp"),
            )
        self.assertIn("no structured result after", summary)
        self.assertEqual(files, [])


class TestOpenAICompatibleLoop(unittest.TestCase):
    def test_immediate_final_json_response(self):
        response = {
            "choices": [{"message": {"role": "assistant", "content": '{"summary": "done", "files": []}'}}]
        }
        with mock.patch.object(backends, "_post_json", return_value=response):
            summary, files, log = backends.run_api_backend(
                {
                    "type": "openai-compatible", "api_key": "k",
                    "base_url": "https://api.example.com/v1", "model": "m",
                },
                "system", "prompt", Path("/tmp"),
            )
        self.assertEqual(summary, "done")

    def test_one_round_of_tool_use_before_final_json(self):
        tool_call_response = {
            "choices": [{
                "message": {
                    "role": "assistant", "content": None,
                    "tool_calls": [{
                        "id": "c1",
                        "function": {"name": "read_file", "arguments": '{"path": "data/README.md"}'},
                    }],
                }
            }]
        }
        final_response = {
            "choices": [{"message": {"role": "assistant", "content": '{"summary": "done", "files": []}'}}]
        }
        with mock.patch.object(backends, "_post_json", side_effect=[tool_call_response, final_response]), \
             mock.patch.object(backends, "_execute_tool", return_value="file contents") as exec_mock:
            summary, files, log = backends.run_api_backend(
                {"type": "openai-compatible", "api_key": "k", "base_url": "https://api.example.com/v1"},
                "system", "prompt", Path("/tmp"),
            )
        self.assertEqual(summary, "done")
        exec_mock.assert_called_once_with("read_file", {"path": "data/README.md"}, Path("/tmp"))


class TestOpenAICompatibleLoopBlankBaseUrl(unittest.TestCase):
    def test_blank_base_url_returns_graceful_failure_instead_of_raising(self):
        summary, files, log = backends.run_api_backend(
            {"type": "openai-compatible", "api_key": "k", "base_url": "", "model": "m"},
            "system", "prompt", Path("/tmp"),
        )
        self.assertIn("API request failed", summary)
        self.assertEqual(files, [])


class TestUnsupportedBackendType(unittest.TestCase):
    def test_returns_error_message(self):
        summary, files, log = backends.run_api_backend(
            {"type": "bogus", "api_key": "k"}, "system", "prompt", Path("/tmp"),
        )
        self.assertIn("unsupported backend type", summary)


if __name__ == "__main__":
    unittest.main()
