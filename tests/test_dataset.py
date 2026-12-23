"""Generated test inputs only. No user photographs or accuracy claims."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from evals import checked_image, validate
from plantrace.engine import encode
from train import fit_real, labelled_pixels


class Dataset(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "manifest.json"
        self.image = Image.new("L", (768, 512), 240)
        draw = ImageDraw.Draw(self.image)
        draw.line((150, 100, 150, 411), 0, 3)
        draw.line((150, 100, 600, 100), 0, 3)
        draw.text((280, 280), "45.21", fill=0, font_size=40)
        raw = encode(self.image)
        (self.path.parent / "plan.png").write_bytes(raw)
        self.row = dict(
            id="one",
            file="plan.png",
            sha256=hashlib.sha256(raw).hexdigest(),
            split="train",
            apartment="A",
            source="first",
            series="old",
            expected="review",
            boundary=[[30, 20], [680, 20], [680, 480], [30, 480]],
            approved=True,
            walls_approved=True,
            walls=[[[150, 100], [150, 411]], [[150, 100], [600, 100]]],
            negative=[[260, 260, 420, 340]],
        )

    def test_partial_labels(self):
        bg, fg = labelled_pixels(self.image, self.row)
        self.assertGreater(len(bg), 20)
        self.assertGreater(len(fg), 1800)
        ImageDraw.Draw(self.image).rectangle((625, 350, 730, 490), fill=0)
        after = labelled_pixels(self.image, self.row)
        self.assertEqual(list(map(len, after)), [len(bg), len(fg)])
        with self.assertRaises(ValueError):
            labelled_pixels(self.image, dict(self.row, negative=[[130, 70, 200, 210]]))

    def test_fit_does_not_read_held_out_photos(self):
        rows = [self.row]
        for split in ("dev", "blind"):
            rows.append(
                dict(
                    self.row,
                    id=split,
                    apartment=split,
                    source=split,
                    series=split,
                    split=split,
                    file="absent.png",
                    sha256=split,
                )
            )
        self.path.write_text(json.dumps(rows))
        fitted = fit_real(self.path)
        self.assertEqual(fitted["train_ids"], ["one"])
        self.assertEqual(len(fitted["beta"]), 7)
        self.assertTrue(np.isfinite(fitted["beta"]).all())
        self.assertEqual(fitted, fit_real(self.path))
        with self.assertRaises(ValueError):
            validate([self.row, dict(rows[1], series="old")])

    def test_bad_labels(self):
        for changes in (
            dict(approved=False),
            dict(walls_approved=False),
            dict(series=None),
            dict(expected="retake"),
            dict(expected="maybe"),
        ):
            with self.assertRaises(ValueError):
                validate([dict(self.row, **changes)])
        for changes in (
            dict(sha256="invalid"),
            dict(file="../plan.png"),
            dict(size=[700, 400]),
            dict(boundary=[[0, 0], [1, 1], [2, 2]]),
        ):
            with self.assertRaises(ValueError):
                checked_image(self.path, dict(self.row, **changes))
