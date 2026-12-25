import unittest
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

from examples import photo
from plantrace.engine import LIMIT, InputError, analyze, encode, read_image
from plantrace.geometry import close, outline, regions
from plantrace.vision import predict, resize, spread


class Geometry(unittest.TestCase):
    def test_fill(self):
        a = np.zeros((70, 80), bool)
        a[5:65, 5:75] = True
        a[6:64, 6:74] = False
        self.assertEqual(regions(a)[0].sum(), 58 * 68)
        a[5, 30:35] = False
        self.assertFalse(regions(a)[0].any())
        self.assertEqual(regions(close(a, 3))[0].sum(), 58 * 68)
        self.assertFalse(a[5, 30])

    def test_topology(self):
        self.assertEqual(len(outline(np.ones((8, 6), bool))), 4)
        self.assertEqual(outline(np.eye(3, dtype=bool)), [])
        a = np.ones((10, 20), bool)
        a[3, 3] = False
        self.assertFalse(outline(a))

    def test_spread(self):
        a = np.random.default_rng(42).random((10, 59))
        expected = np.stack([a[:, max(0, i - 5) : i + 6].max(1) for i in range(59)], 1)
        np.testing.assert_array_equal(spread(a, 5), expected)

    def test_rotation(self):
        im = resize(read_image(photo("PT-024")))
        mask, info = predict(im)
        self.assertAlmostEqual(info["angle"], 2.25, delta=0.75)
        self.assertEqual(mask.shape, im.size[::-1])

    def test_different_photos_produce_different_geometry(self):
        a, _ = analyze(photo("PT-002"))
        b, _ = analyze(photo("PT-015"))
        self.assertNotEqual(a["contour"], b["contour"])
        self.assertFalse(a["fallback"] or b["fallback"])

    def test_export_in_original_coordinates(self):
        raw = photo("PT-002")
        a, files = analyze(raw)
        self.assertIn(a["status"], {"ok", "review"})
        self.assertEqual(a["contour"], analyze(raw)[0]["contour"])
        w, h = read_image(raw).size
        self.assertEqual(read_image(files["mask.png"]).size, (w, h))
        self.assertEqual(ET.fromstring(files["plan.svg"]).get("viewBox"), f"0 0 {w} {h}")
        self.assertGreater(len(a["contour"]), 3)
        self.assertTrue(all(0 <= x < w and 0 <= y < h for x, y in a["contour"]))

    def test_cropped_plan(self):
        j, files = analyze(photo("PT-014"))
        self.assertEqual(j["status"], "retake")
        self.assertNotIn("plan.svg", files)
        self.assertEqual(j["contour"], [])

    def test_disconnected_areas_require_review(self):
        j, _ = analyze(photo("PT-017"))
        self.assertTrue(j["multiple"])
        self.assertNotEqual(j["status"], "ok")

    def test_bad_input(self):
        for raw in (b"not an image", b"x" * (LIMIT + 1)):
            with self.assertRaises(InputError):
                analyze(raw)

    def test_transparency(self):
        im = Image.new("RGBA", (420, 390), (0, 0, 0, 0))
        self.assertEqual(resize(read_image(encode(im))).getpixel((0, 0)), 255)
