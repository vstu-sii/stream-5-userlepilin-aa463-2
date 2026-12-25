"""Use pilot photos for fitting tests, never promote provisional labels."""

import unittest
from unittest.mock import patch

import numpy as np

from evals import checked_image, validate
from pilot import LABELS, dataset
from plantrace.engine import read_image
from train import fit_probes, fit_real, labelled_pixels


class Dataset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = dataset()
        cls.train = [r for r in cls.rows if r["split"] == "train"]
        cls.dev = [r for r in cls.rows if r["split"] == "dev"]

    def test_partial_labels(self):
        row = self.train[0]
        image = read_image(checked_image(LABELS, row))
        bg, fg = labelled_pixels(image, row)
        self.assertGreater(len(bg), 20)
        self.assertGreater(len(fg), 20)
        with self.assertRaises(ValueError):
            labelled_pixels(image, dict(row, negative=[[0, 0, image.width-1, image.height-1]]))

    def test_fit_does_not_read_held_out_photos(self):
        with patch("train.checked_image", wraps=checked_image) as read:
            fitted = fit_probes(LABELS, self.train)
        self.assertEqual([call.args[1]["id"] for call in read.call_args_list], fitted["train_ids"])
        self.assertEqual(set(fitted["train_ids"]), {r["id"] for r in self.train})
        self.assertEqual(len(fitted["beta"]), 7)
        self.assertTrue(np.isfinite(fitted["beta"]).all())
        with self.assertRaises(ValueError):
            fit_probes(LABELS, self.train + self.dev[:1])

    def test_provisional_is_not_reviewed(self):
        for fn in (lambda: validate(self.rows), lambda: fit_real(LABELS)):
            with self.assertRaises(ValueError):
                fn()

    def test_reject_other_sources(self):
        for flag in (True, None, 0, "false"):
            row = dict(self.train[0], synthetic=flag)
            with self.assertRaises(ValueError):
                fit_probes(LABELS, [row])
            with self.assertRaisesRegex(ValueError, "explicitly real"):
                validate([row])

    def test_bad_labels(self):
        for changes in (
            dict(sha256="invalid"),
            dict(file="../plan.png"),
            dict(size=[700, 400]),
            dict(boundary=[[0, 0], [1, 1], [2, 2]]),
        ):
            with self.assertRaises(ValueError):
                checked_image(LABELS, dict(self.dev[0], **changes))
