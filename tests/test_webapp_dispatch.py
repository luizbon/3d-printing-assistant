import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import quote, unquote

from scripts import webapp
from scripts import webapp_api_backends


class TestDeleteBackendWithURLEncoding(unittest.TestCase):
    """Test that query parameter parsing correctly handles URL-encoded backend IDs."""

    def setUp(self):
        """Set up mocked backends storage."""
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        config_dir = Path(self._tmpdir.name)
        backends_file = config_dir / "ai-backends.json"

        # Patch the backends module to use our temp directory
        self.backends_patcher = mock.patch.object(
            webapp_api_backends, "CONFIG_DIR", config_dir
        )
        self.backends_file_patcher = mock.patch.object(
            webapp_api_backends, "BACKENDS_FILE", backends_file
        )
        self.backends_patcher.start()
        self.backends_file_patcher.start()
        self.addCleanup(self.backends_patcher.stop)
        self.addCleanup(self.backends_file_patcher.stop)

    def test_query_string_parsing_with_url_encoded_id_containing_parentheses(self):
        """Test that URL-encoded query parameters are decoded before use."""
        # Create a backend with special characters
        backend_id = "my-backend-(test)-abc123"
        backend = {
            "id": backend_id,
            "type": "anthropic",
            "label": "My Backend (Test)",
            "api_key": "sk-test",
        }
        webapp_api_backends.upsert_backend(backend)

        # Verify backend exists
        loaded = webapp_api_backends.load_backends()
        self.assertEqual(len(loaded), 1)

        # Simulate what the frontend does: URL-encode the backend ID
        # encodeURIComponent("my-backend-(test)-abc123") => "my-backend-%28test%29-abc123"
        encoded_id = quote(backend_id, safe="")
        self.assertNotEqual(encoded_id, backend_id)  # Verify encoding happened
        self.assertIn("%28", encoded_id)  # Verify '(' was encoded

        # Build the query string as it comes from the HTTP request
        query_string = f"id={encoded_id}"

        # Parse the query string WITHOUT decoding (current buggy behavior)
        params_buggy = dict(
            p.split("=", 1) for p in query_string.split("&") if "=" in p
        )
        buggy_id = params_buggy.get("id", "")
        self.assertEqual(buggy_id, encoded_id)

        # Try to delete with the buggy ID (won't match actual ID)
        remaining = webapp_api_backends.delete_backend(buggy_id)
        # This should NOT delete anything since the encoded ID won't match
        self.assertEqual(len(remaining), 1,
                        "Without URL decoding, the delete fails to match the ID")

        # Now parse WITH decoding (fixed behavior)
        params_fixed = dict(
            p.split("=", 1) for p in query_string.split("&") if "=" in p
        )
        fixed_id = unquote(params_fixed.get("id", ""))
        self.assertEqual(fixed_id, backend_id)

        # Try to delete with the fixed (decoded) ID (should succeed)
        remaining = webapp_api_backends.delete_backend(fixed_id)
        self.assertEqual(len(remaining), 0,
                        "With URL decoding, the delete should succeed")

    def test_query_string_parsing_with_url_encoded_id_containing_special_chars(self):
        """Test URL decoding with various special characters."""
        backend_id = "api-backend:prod_env-123"
        backend = {
            "id": backend_id,
            "type": "anthropic",
            "label": "API Backend: Prod Env",
            "api_key": "sk-test",
        }
        webapp_api_backends.upsert_backend(backend)

        # URL-encode the ID
        encoded_id = quote(backend_id, safe="")
        query_string = f"id={encoded_id}"

        # Parse with decoding
        params = dict(
            p.split("=", 1) for p in query_string.split("&") if "=" in p
        )
        decoded_id = unquote(params.get("id", ""))
        self.assertEqual(decoded_id, backend_id)

        # Delete should succeed with decoded ID
        remaining = webapp_api_backends.delete_backend(decoded_id)
        self.assertEqual(len(remaining), 0)


class TestDoDeleteWithURLEncoding(unittest.TestCase):
    """Test do_DELETE method query parameter URL decoding."""

    def setUp(self):
        """Set up mocked backends storage."""
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        config_dir = Path(self._tmpdir.name)
        backends_file = config_dir / "ai-backends.json"

        self.backends_patcher = mock.patch.object(
            webapp_api_backends, "CONFIG_DIR", config_dir
        )
        self.backends_file_patcher = mock.patch.object(
            webapp_api_backends, "BACKENDS_FILE", backends_file
        )
        self.backends_patcher.start()
        self.backends_file_patcher.start()
        self.addCleanup(self.backends_patcher.stop)
        self.addCleanup(self.backends_file_patcher.stop)

    def test_do_delete_correctly_handles_url_encoded_id(self):
        """Test that do_DELETE decodes URL-encoded backend IDs before deletion."""
        backend_id = "my-backend-(test)-xyz"
        backend = {
            "id": backend_id,
            "type": "anthropic",
            "label": "My Backend (Test)",
            "api_key": "sk-test",
        }
        webapp_api_backends.upsert_backend(backend)

        # Verify backend exists
        self.assertEqual(len(webapp_api_backends.load_backends()), 1)

        # Simulate HTTP request with URL-encoded ID in query string
        # Frontend sends: DELETE /api/backends/config?id=my-backend-%28test%29-xyz
        handler = webapp.Handler.__new__(webapp.Handler)
        encoded_id = quote(backend_id, safe="")
        handler.path = f"/api/backends/config?id={encoded_id}"

        # Mock _authed to return True and _json to capture response
        handler._authed = mock.Mock(return_value=True)
        response_data = {}
        def mock_json(code, obj):
            response_data["code"] = code
            response_data["obj"] = obj
        handler._json = mock_json

        # Call do_DELETE
        handler.do_DELETE()

        # With the fix, the backend should be deleted
        self.assertEqual(response_data["code"], 200)
        self.assertEqual(len(response_data["obj"]["backends"]), 0,
                        "After fix, URL-encoded ID should be decoded and backend deleted")


class TestHandleBackendConfigPostValidation(unittest.TestCase):
    """Test that _handle_backend_config_post rejects incomplete configs with
    a 400, rather than silently persisting an empty base_url or model."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        config_dir = Path(self._tmpdir.name)
        backends_file = config_dir / "ai-backends.json"
        self.backends_patcher = mock.patch.object(
            webapp_api_backends, "CONFIG_DIR", config_dir
        )
        self.backends_file_patcher = mock.patch.object(
            webapp_api_backends, "BACKENDS_FILE", backends_file
        )
        self.backends_patcher.start()
        self.backends_file_patcher.start()
        self.addCleanup(self.backends_patcher.stop)
        self.addCleanup(self.backends_file_patcher.stop)

    def _post(self, body):
        handler = webapp.Handler.__new__(webapp.Handler)
        payload = json.dumps(body).encode()
        handler.headers = {"Content-Length": str(len(payload))}
        handler.rfile = io.BytesIO(payload)
        response_data = {}

        def mock_json(code, obj):
            response_data["code"] = code
            response_data["obj"] = obj

        handler._json = mock_json
        handler._handle_backend_config_post()
        return response_data

    def test_rejects_empty_base_url_for_openai_compatible(self):
        response = self._post({
            "type": "openai-compatible", "api_key": "sk-test",
            "model": "m", "base_url": "",
        })
        self.assertEqual(response["code"], 400)
        self.assertIn("base_url", response["obj"]["error"])
        self.assertEqual(webapp_api_backends.load_backends(), [])

    def test_rejects_empty_model(self):
        response = self._post({
            "type": "anthropic", "api_key": "sk-test", "model": "",
        })
        self.assertEqual(response["code"], 400)
        self.assertIn("model", response["obj"]["error"])
        self.assertEqual(webapp_api_backends.load_backends(), [])

    def test_accepts_complete_openai_compatible_config(self):
        response = self._post({
            "type": "openai-compatible", "api_key": "sk-test",
            "model": "m", "base_url": "https://api.example.com/v1",
        })
        self.assertEqual(response["code"], 200)
        self.assertEqual(len(webapp_api_backends.load_backends()), 1)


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


class TestWebappRoutesAndHandlers(unittest.TestCase):
    def _make_handler(self, path="/", body=None, token=None, headers=None):
        handler = webapp.Handler.__new__(webapp.Handler)
        handler.path = path
        raw = json.dumps(body).encode() if body is not None else b""
        hdrs = {"Content-Length": str(len(raw))}
        if token is not None:
            hdrs["Cookie"] = f"token={token}"
        if headers:
            hdrs.update(headers)
        handler.headers = hdrs
        handler.rfile = io.BytesIO(raw)
        handler.wfile = io.BytesIO()
        handler.sent = {"code": None, "headers": {}}

        def send_response(code):
            handler.sent["code"] = code

        def send_header(k, v):
            handler.sent["headers"][k] = v

        handler.send_response = send_response
        handler.send_header = send_header
        handler.end_headers = lambda: None
        return handler

    def _json_body(self, handler):
        return json.loads(handler.wfile.getvalue().decode())

    def test_auth_403_and_unknown_routes_404(self):
        h = self._make_handler("/api/status", token="wrong")
        h.do_GET()
        self.assertEqual(h.sent["code"], 403)

        h2 = self._make_handler(f"/api/unknown?token={webapp.TOKEN}")
        h2.do_GET()
        self.assertEqual(h2.sent["code"], 404)

        h3 = self._make_handler(f"/api/unknown?token={webapp.TOKEN}")
        h3.do_POST()
        self.assertEqual(h3.sent["code"], 404)

    def test_get_routes_and_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "models").mkdir()
            (root / "models" / "p.png").write_bytes(b"PNGDATA")
            with mock.patch.object(webapp, "REPO_ROOT", root):
                h = self._make_handler(f"/api/files/models%2Fp.png?token={webapp.TOKEN}")
                h.do_GET()
                self.assertEqual(h.sent["code"], 200)
                self.assertEqual(h.sent["headers"]["Content-Type"], "image/png")
                self.assertEqual(h.wfile.getvalue(), b"PNGDATA")

                h_trav = self._make_handler(f"/api/files/..%2Fsecret?token={webapp.TOKEN}")
                h_trav.do_GET()
                self.assertEqual(h_trav.sent["code"], 403)

                h_miss = self._make_handler(f"/api/files/models%2Fmissing.png?token={webapp.TOKEN}")
                h_miss.do_GET()
                self.assertEqual(h_miss.sent["code"], 404)

        with mock.patch.object(webapp.webapp_harnesses, "discover_harnesses", return_value=[]), \
             mock.patch.object(webapp.webapp_api_backends, "list_backends_redacted", return_value=[]):
            hs = self._make_handler(f"/api/status?token={webapp.TOKEN}")
            hs.do_GET()
            self.assertEqual(hs.sent["code"], 200)
            self.assertTrue(self._json_body(hs)["running"])

        hf = self._make_handler(f"/api/features?token={webapp.TOKEN}")
        hf.do_GET()
        self.assertEqual(hf.sent["code"], 200)
        self.assertIn("groups", self._json_body(hf))

        hi = self._make_handler(f"/?token={webapp.TOKEN}")
        hi.do_GET()
        self.assertEqual(hi.sent["code"], 200)

    def test_post_run_and_structured_prompt(self):
        h = self._make_handler(f"/api/run?token={webapp.TOKEN}", body={"prompt": "make cube"})
        h._run_child = mock.Mock(return_value=("ok", ["models/a.stl"], "log"))
        fake_report = mock.Mock(
            printable=True,
            preview_png="models/a.preview.png",
            heatmap_png="models/a.heatmap.png",
            warnings=[],
        )
        fake_report.summary_lines.return_value = ["Ready to print"]
        fake_svc = mock.Mock()
        fake_svc.assess.return_value = fake_report
        with mock.patch.object(webapp, "_print_check_service", return_value=fake_svc):
            h.do_POST()
        self.assertEqual(h.sent["code"], 200)
        resp = self._json_body(h)
        self.assertEqual(resp["summary"], "ok")
        self.assertIn("models/a.preview.png", resp["files"])
        self.assertEqual(resp["checks"][0]["printable"], True)
        self.assertEqual(resp["checks"][0]["summary"], ["Ready to print"])

        h_bad = self._make_handler(f"/api/run?token={webapp.TOKEN}", body={})
        h_bad.do_POST()
        self.assertEqual(h_bad.sent["code"], 400)

        prompt = h._structured_prompt("map", {"location": "Niteroi"})
        self.assertIn("Niteroi", prompt)
        self.assertIn("osm_map.py", prompt)

    def test_post_upload_and_printer_profile_handlers(self):
        import base64
        with tempfile.TemporaryDirectory() as tmp:
            models_dir = Path(tmp)
            b64 = base64.b64encode(b"imgbytes").decode()
            with mock.patch.object(webapp, "MODELS_DIR", models_dir):
                h = self._make_handler(
                    f"/api/upload?token={webapp.TOKEN}",
                    body={"data": f"data:image/png;base64,{b64}", "filename": "test.png"},
                )
                h.do_POST()
                self.assertEqual(h.sent["code"], 200)
                self.assertTrue(self._json_body(h)["path"].startswith("models/uploads/"))

        with mock.patch.object(webapp.webapp_printer_profiles, "upsert_profile", return_value=[{"id": "p1"}]), \
             mock.patch.object(webapp.webapp_printer_profiles, "get_active_id", return_value="p1"), \
             mock.patch.object(webapp.webapp_printer_profiles, "activate_profile", return_value={"id": "p1"}):
            hp = self._make_handler(
                f"/api/printer-profiles?token={webapp.TOKEN}",
                body={"id": "p1", "label": "Kobra S1"},
            )
            hp.do_POST()
            self.assertEqual(hp.sent["code"], 200)

            ha = self._make_handler(
                f"/api/printer-profiles/activate?token={webapp.TOKEN}",
                body={"id": "p1"},
            )
            ha.do_POST()
            self.assertEqual(ha.sent["code"], 200)

        hl = self._make_handler(
            f"/api/printer-profiles/lookup?token={webapp.TOKEN}",
            body={"query": "Anycubic Kobra S1"},
        )
        hl._run_child = mock.Mock(return_value=(json.dumps({"printer": "Kobra S1"}), [], ""))
        hl.do_POST()
        self.assertEqual(hl.sent["code"], 200)
        self.assertEqual(self._json_body(hl)["draft"]["printer"], "Kobra S1")


if __name__ == "__main__":
    unittest.main()
