import unittest
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image, ImageDraw

from examples import plan, sample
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
        im = plan().rotate(9, fillcolor=245)
        mask, info = predict(im)
        self.assertAlmostEqual(info["angle"], -9, delta=0.75)
        self.assertEqual(mask.shape, (576, 768))

    def test_door_stays_open(self):
        mask, _ = predict(plan(3))
        self.assertFalse(mask[140:160, 375:394].any())
        self.assertTrue(mask[125, 384])

    def test_new_layout(self):
        im = plan()
        raw = encode(im)
        a, files = analyze(raw)
        self.assertEqual(a["status"], "ok")
        self.assertEqual(a["cells"], 3)
        self.assertEqual(a["contour"], analyze(raw)[0]["contour"])
        self.assertEqual(read_image(files["mask.png"]).size, im.size)
        ET.fromstring(files["plan.svg"])
        self.assertGreater(len(a["contour"]), 3)
        ImageDraw.Draw(im).line((500, 245, 500, 520), 30, 8)
        b, m = analyze(encode(im))
        self.assertNotEqual(files["mask.png"], m["mask.png"])
        self.assertEqual(b["cells"], 4)

    def test_no_plan(self):
        for kind in ("blank", "defocus"):
            j, files = analyze(encode(sample(dict(layout=0, change=kind))))
            self.assertEqual(j["status"], "retake")
            self.assertNotIn("plan.svg", files)
            self.assertEqual(j["contour"], [])

    def test_multiple_plans(self):
        j, _ = analyze(encode(sample(dict(layout=0, change="two"))))
        self.assertNotEqual(j["status"], "ok")

    def test_bad_input(self):
        for raw in (b"not an image", b"x" * (LIMIT + 1)):
            with self.assertRaises(InputError):
                analyze(raw)

    def test_transparency(self):
        im = Image.new("RGBA", (420, 390), (0, 0, 0, 0))
        self.assertEqual(resize(read_image(encode(im))).getpixel((0, 0)), 255)
