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


if __name__ == "__main__":
    unittest.main()
