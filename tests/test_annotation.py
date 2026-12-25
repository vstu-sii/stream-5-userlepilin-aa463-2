"""Exercise review with generated images in a temporary directory only."""

import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from annotation.store import Store, check_groups, simple
from evals import validate
from plantrace.engine import encode


class Review(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pilot = self.root / "pilot.json"
        im = Image.new("RGB", (64, 64), "white")
        data = encode(im)
        (self.root / "one.png").write_bytes(data)
        self.row = dict(
            id="PT-001",
            file="one.png",
            size=[64, 64],
            split="dev",
            sha256=hashlib.sha256(data).hexdigest(),
            pixels=hashlib.sha256(im.tobytes()).hexdigest(),
            synthetic=False,
            approved=False,
            version=0,
            apartment="",
            series="",
            source="",
            expected="ok",
            uc="UC1",
            boundary=[[2, 2], [60, 2], [60, 60], [2, 60]],
            walls=[],
            negative=[],
            note="",
            balcony="",
            edge="test",
        )
        for file in [self.pilot, self.root / "drafts.json"]:
            file.write_text(json.dumps([self.row]))
        with (self.root / "index.csv").open("w") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["id", "file", "size", "sha256", "width", "height", "pixels"],
                extrasaction="ignore",
            )
            writer.writeheader()
            writer.writerow(dict(self.row, size=len(data), width=64, height=64))
        self.store = self.open()

    def open(self):
        return Store(self.root, self.root, self.pilot)

    def test_explicit_review_and_version(self):
        with self.assertRaises(ValueError):
            self.store.save(dict(self.row, action="approve"))
        with self.assertRaises(ValueError):
            self.store.save(dict(self.row, action="draft", split="blind"))
        draft = self.store.save(dict(self.row, action="draft", note="local", approved=True))
        self.assertFalse(draft["approved"])
        self.assertEqual(self.open().rows()[0]["note"], "local")
        with self.assertRaises(ValueError):
            self.store.save(dict(self.row, action="draft"))
        signed = self.store.save(
            dict(
                draft,
                action="approve",
                checked=True,
                groups=True,
                apartment="flat",
                series="blue",
                source="src",
                balcony="none",
            )
        )
        self.assertTrue(self.open().rows()[0]["approved"])
        revised = self.store.save(dict(signed, action="draft", note="pending"))
        self.assertFalse(revised["approved"])
        self.assertIsNone(revised["reviewed_at"])
        with self.assertRaises(ValueError):
            self.store.export()
        self.assertFalse((self.root / "plantrace-reviewed.json").exists())

    def test_reject_crossings_and_out_of_bounds(self):
        self.assertTrue(simple(self.row["boundary"]))
        self.assertFalse(simple([[0, 0], [6, 5], [0, 6], [4, 0]]))
        self.assertFalse(simple([[0, 0], [0, 1], [0, 2]]))
        with self.assertRaises(ValueError):
            self.store.save(dict(self.row, action="draft", boundary=[[-1, 0]]))
        with self.assertRaises(ValueError):
            self.store.save(dict(self.row, action="draft", expected="retake"))

    def test_reject_leaks(self):
        first = dict(self.row, apartment="a", source="blue", series="s", approved=True)
        other = dict(
            first,
            id="PT-002",
            apartment="b",
            source="red",
            series="x",
            split="blind",
            sha256="different",
            pixels="other",
        )
        for field in ("apartment", "series", "source", "pixels"):
            changed = dict(other)
            changed[field] = first[field] if field == "pixels" else " " + first[field].upper() + " "
            for fn in (validate, check_groups):
                with self.assertRaises(ValueError):
                    fn([first, changed])
