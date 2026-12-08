import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import webapp_printer_profiles as profiles


class TestPrinterProfileStorage(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        data_dir = Path(self._tmpdir.name)
        profiles_file = data_dir / "printer-profiles.json"
        profile_md_file = data_dir / "printer-profile.md"
        for name, value in (
            ("DATA_DIR", data_dir),
            ("PROFILES_FILE", profiles_file),
            ("PROFILE_MD_FILE", profile_md_file),
        ):
            patcher = mock.patch.object(profiles, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.profiles_file = profiles_file
        self.profile_md_file = profile_md_file

    def _profile(self, **overrides):
        base = {
            "id": "ender3",
            "label": "Ender 3",
            "printer": "Creality Ender 3",
            "build_volume": "220 x 220 x 250 mm",
            "nozzle_size": "0.4mm",
            "nozzle_type": "Hardened steel",
            "materials": "PLA, PETG",
            "slicer": "PrusaSlicer",
            "notes": "Bed adhesion needs a glue stick.",
        }
        base.update(overrides)
        return base

    def test_load_profiles_empty_when_file_missing(self):
        self.assertEqual(profiles.load_profiles(), [])

    def test_get_active_id_none_when_file_missing(self):
        self.assertIsNone(profiles.get_active_id())

    def test_upsert_then_load_round_trips(self):
        p = self._profile()
        profiles.upsert_profile(p)
        self.assertEqual(profiles.load_profiles(), [p])

    def test_upsert_replaces_existing_id(self):
        profiles.upsert_profile(self._profile(label="First"))
        profiles.upsert_profile(self._profile(label="Second"))
        loaded = profiles.load_profiles()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0]["label"], "Second")

    def test_get_profile_returns_none_for_unknown_id(self):
        self.assertIsNone(profiles.get_profile("nonexistent"))

    def test_delete_profile_removes_entry(self):
        profiles.upsert_profile(self._profile())
        remaining = profiles.delete_profile("ender3")
        self.assertEqual(remaining, [])

    def test_delete_active_profile_clears_active_id(self):
        profiles.upsert_profile(self._profile())
        profiles.activate_profile("ender3")
        profiles.delete_profile("ender3")
        self.assertIsNone(profiles.get_active_id())

    def test_delete_inactive_profile_keeps_active_id(self):
        profiles.upsert_profile(self._profile(id="a", label="A"))
        profiles.upsert_profile(self._profile(id="b", label="B"))
        profiles.activate_profile("a")
        profiles.delete_profile("b")
        self.assertEqual(profiles.get_active_id(), "a")

    def test_load_profiles_ignores_malformed_json(self):
        self.profiles_file.parent.mkdir(parents=True, exist_ok=True)
        self.profiles_file.write_text("not json")
        self.assertEqual(profiles.load_profiles(), [])

    def test_load_profiles_drops_entries_without_id(self):
        self.profiles_file.parent.mkdir(parents=True, exist_ok=True)
        self.profiles_file.write_text('{"active_id": null, "profiles": [{"label": "no id"}]}')
        self.assertEqual(profiles.load_profiles(), [])

    def test_render_markdown_includes_all_fields(self):
        md = profiles.render_markdown(self._profile())
        self.assertIn("Creality Ender 3", md)
        self.assertIn("220 x 220 x 250 mm", md)
        self.assertIn("0.4mm", md)
        self.assertIn("Hardened steel", md)
        self.assertIn("PLA, PETG", md)
        self.assertIn("PrusaSlicer", md)
        self.assertIn("Bed adhesion needs a glue stick.", md)

    def test_activate_profile_sets_active_id_and_writes_markdown(self):
        profiles.upsert_profile(self._profile())
        result = profiles.activate_profile("ender3")
        self.assertEqual(result["id"], "ender3")
        self.assertEqual(profiles.get_active_id(), "ender3")
        self.assertIn("Creality Ender 3", self.profile_md_file.read_text())

    def test_activate_unknown_profile_returns_none_and_does_not_write(self):
        result = profiles.activate_profile("nonexistent")
        self.assertIsNone(result)
        self.assertFalse(self.profile_md_file.exists())


if __name__ == "__main__":
    unittest.main()
