import unittest
from scripts.osm_map import bbox_from_google_maps, building_height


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

    def test_building_height_tags(self):
        self.assertEqual(building_height({"height": "25.5"}), (25.5, "height"))
        self.assertEqual(building_height({"building:levels": "4"}), (12.0, "levels"))
        self.assertEqual(building_height({}), (10.0, "fallback"))


if __name__ == "__main__":
    unittest.main()
