import unittest
from pathlib import Path
from unittest import mock

from scripts import webapp


class TestRunChildDispatch(unittest.TestCase):
    def _handler(self):
        return webapp.Handler.__new__(webapp.Handler)

    def test_dispatches_to_harness_when_id_matches_a_harness(self):
        fake_harness = mock.Mock(
            id="pi",
            executable="pi",
            build_cmd=lambda executable, p: ["pi", p],
            parse_output=lambda s: {"summary": "ok", "files": []},
        )
        handler = self._handler()
        with mock.patch.object(webapp.webapp_harnesses, "get_harness", return_value=fake_harness), \
             mock.patch.object(webapp.subprocess, "run") as run_mock:
            run_mock.return_value = mock.Mock(stdout='{"summary": "ok", "files": []}', stderr="")
            summary, files, log = handler._run_child("do it", "pi")
        self.assertEqual(summary, "ok")
        self.assertEqual(files, [])

    def test_dispatches_to_api_backend_when_id_matches_a_configured_backend(self):
        handler = self._handler()
        with mock.patch.object(webapp.webapp_harnesses, "get_harness", return_value=None), \
             mock.patch.object(webapp.webapp_api_backends, "get_backend",
                                return_value={"id": "my-key", "type": "anthropic", "api_key": "k"}), \
             mock.patch.object(webapp.webapp_api_backends, "run_api_backend",
                                return_value=("done", [], "")) as run_mock:
            summary, files, log = handler._run_child("do it", "my-key")
        self.assertEqual(summary, "done")
        run_mock.assert_called_once()

    def test_unknown_backend_returns_error_message(self):
        handler = self._handler()
        with mock.patch.object(webapp.webapp_harnesses, "get_harness", return_value=None), \
             mock.patch.object(webapp.webapp_api_backends, "get_backend", return_value=None):
            summary, files, log = handler._run_child("do it", "nonexistent")
        self.assertIn("unknown backend", summary)


if __name__ == "__main__":
    unittest.main()
