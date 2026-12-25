"""Exercise review with generated images in a temporary directory only."""

import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from annotation.store import Store, check_groups, review_queue, simple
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

    def test_unknown_listing_stays_unknown(self):
        decision = dict(self.row, action="approve", checked=True, balcony="excluded")
        with self.assertRaises(ValueError):
            self.store.save(decision)
        signed = self.store.save(dict(decision, groups=True))
        self.assertTrue(self.open().rows()[0]["visual_duplicate_check"])
        for field in ("apartment", "series", "source"):
            self.assertEqual(signed[field], "")
        validate([signed])
        for change in (dict(pixels=""), dict(visual_duplicate_check=False), dict(reviewed_at=None)):
            with self.assertRaises(ValueError):
                validate([dict(signed, **change)])
        with self.assertRaises(ValueError):
            self.store.export(golden=True)
        self.assertFalse((self.root / "plantrace-golden.json").exists())

    def test_retake_without_balcony_guess(self):
        signed = self.store.save(dict(
            self.row, action="approve", checked=True, groups=True, expected="retake", boundary=[]
        ))
        self.assertEqual(signed["uc"], "UC3")
        self.assertFalse(signed["balcony"])

    def test_review_queue_does_not_assign_splits(self):
        rows = [
            dict(self.row, id=str(n), sha256=str(n),
                 split="train" if n < 10 else "dev" if n < 21 else "reserve",
                 expected="retake" if n == 49 else "review" if n > 20 else "ok")
            for n in range(50)
        ]
        original = json.dumps(rows)
        queue = review_queue(rows)
        self.assertEqual(len(set(queue)), 30)
        self.assertEqual(queue[:11], [str(n) for n in range(10, 21)])
        self.assertTrue(all(int(n) >= 10 for n in queue))
        self.assertIn("49", queue)
        self.assertEqual(json.dumps(rows), original)

    def test_golden_is_separate_from_training(self):
        # All records here use generated inputs in the temporary fixture.
        cases = []
        for i in range(31):
            im = Image.new("RGB", (64, 64), (i, 2, 3))
            raw = encode(im)
            filename = f"{i}.png"
            (self.root / filename).write_bytes(raw)
            cases.append(dict(
                self.row, id=f"PT-{i+1:03d}", file=filename,
                sha256=hashlib.sha256(raw).hexdigest(),
                pixels=hashlib.sha256(im.tobytes()).hexdigest(),
                split="train" if i == 30 else "dev" if i < 11 else "reserve"
            ))
        self.store.base = cases
        self.store.fixed = {r["id"]:r["split"] for r in cases if r["split"] != "reserve"}
        for i, case in enumerate(cases[:30]):
            self.store.save(dict(
                case, split="dev" if i < 11 else "blind",
                expected="retake" if i == 29 else "review" if i >= 10 else "ok",
                boundary=[] if i == 29 else case["boundary"], balcony="none",
                action="approve", checked=True, groups=True,
            ))
        exported = json.loads(self.store.export(golden=True).read_text())
        self.assertEqual(len(exported), 30)
        self.assertEqual({r["uc"] for r in exported}, {"UC1", "UC2", "UC3"})
        self.assertNotIn("train", {r["split"] for r in exported})
        with self.assertRaises(ValueError):
            self.store.export()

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
