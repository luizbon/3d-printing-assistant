import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import trimesh

from scripts import osm_map
from scripts.osm_map import bbox_from_google_maps, building_height


def _box_extrude(poly, height=1.0, **_kw):
    minx, miny, maxx, maxy = poly.bounds
    m = trimesh.creation.box((max(maxx - minx, 0.1), max(maxy - miny, 0.1), height))
    m.apply_translation([(minx + maxx) / 2, (miny + maxy) / 2, height / 2])
    return m


class TestOsmMap(unittest.TestCase):
    def test_bbox_from_google_maps_zoom(self):
        url = "https://www.google.com/maps/@-22.907,-43.126,16z"
        s, w, n, e, label = bbox_from_google_maps(url)
        self.assertLess(s, n)
        self.assertLess(w, e)
        self.assertIn("z16", label)

    def test_bbox_from_google_maps_meters_alt(self):
        url = "https://www.google.com.au/maps/@-22.9076495,-43.1183143,2132m/data=!3m1!1e3?entry=ttu"
        s, w, n, e, label = bbox_from_google_maps(url)
        self.assertLess(s, n)
        self.assertLess(w, e)
        self.assertAlmostEqual((s + n) / 2.0, -22.9076495, places=4)
        self.assertAlmostEqual((w + e) / 2.0, -43.1183143, places=4)
        self.assertIn("2132m", label)

    def test_bbox_from_google_maps_other_forms(self):
        s, w, n, e, label = bbox_from_google_maps(
            "https://www.google.com/maps/place/Test/data=!3d-22.907!4d-43.126!15z"
        )
        self.assertIn("z15", label)
        s2, w2, n2, e2, label2 = bbox_from_google_maps("https://www.google.com/maps?ll=-22.907,-43.126&z=17")
        self.assertIn("z17", label2)

        fake_resp = SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: [{"boundingbox": ["-22.91", "-22.90", "-43.13", "-43.12"], "display_name": "Niteroi"}],
        )
        with mock.patch("scripts.osm_map.requests.get", return_value=fake_resp):
            s3, w3, n3, e3, label3 = bbox_from_google_maps("https://maps.google.com/?q=Niteroi")
        self.assertEqual(label3, "Niteroi")

        with self.assertRaises(SystemExit):
            bbox_from_google_maps("https://example.com/nope")

    def test_building_height_tags(self):
        self.assertEqual(building_height({"height": "25.5"}), (25.5, "height"))
        self.assertEqual(building_height({"building:levels": "4"}), (12.0, "levels"))
        self.assertEqual(building_height({}), (10.0, "fallback"))

    def test_main_with_mocked_overpass(self):
        overpass_payload = {
            "elements": [
                {
                    "type": "way",
                    "tags": {"height": "12"},
                    "geometry": [
                        {"lat": -22.906, "lon": -43.126},
                        {"lat": -22.906, "lon": -43.1255},
                        {"lat": -22.9055, "lon": -43.1255},
                        {"lat": -22.9055, "lon": -43.126},
                        {"lat": -22.906, "lon": -43.126},
                    ],
                }
            ]
        }
        fake_post = SimpleNamespace(status_code=200, json=lambda: overpass_payload)
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("scripts.osm_map.requests.post", return_value=fake_post), mock.patch(
                "trimesh.creation.extrude_polygon", side_effect=_box_extrude
            ):
                osm_map.main(["--bbox", "-22.91,-43.13,-22.90,-43.12", "--output-dir", tmp, "--longest-mm", "80"])
            out = Path(tmp)
            self.assertTrue((out / "map.stl").exists())
            self.assertTrue((out / "map.3mf").exists())
            meta = json.loads((out / "meta.json").read_text())
            self.assertEqual(meta["buildings"], 1)


if __name__ == "__main__":
    unittest.main()
