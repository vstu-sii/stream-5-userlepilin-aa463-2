"""Isolated tests of the review state machine. No access to the user review store."""

import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path


from annotation.store import Store, check_groups, review_queue, simple, zone_points
from annotation.bundle import check
from evals import checked_image, validate
from plantrace.engine import read_image
from pilot import LABELS, dataset


class Review(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pilot = self.root / "pilot.json"
        example = next(r for r in dataset() if r["split"] == "dev" and r["boundary"])
        data = checked_image(LABELS, example)
        im = read_image(data)
        (self.root / "one.webp").write_bytes(data)
        self.row = dict(
            id="PT-001",
            file="one.webp",
            size=list(im.size),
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
            boundary=example["boundary"],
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
            writer.writerow(dict(self.row, size=len(data), width=im.width, height=im.height))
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

    def test_zone_corners_roundtrip_keeps_contour_and_other_zone(self):
        # Two areas of the existing dev image, edited only in this temporary store.
        w, h = self.row["size"]
        boxes = [[1, 1, w - 1, h // 4], [w // 2, h // 2, w - 1, h - 1]]
        original = dict(self.row, unknown=boxes)
        self.store.base = [original]
        moved = zone_points(boxes[0])
        moved[1][1] += 6
        result = self.store.save(dict(original, action="draft", unknown=[moved, boxes[1]]))
        self.assertEqual(self.open().rows()[0]["unknown"], [moved, boxes[1]])
        self.assertEqual(result["boundary"], original["boundary"])
        self.assertFalse(result["approved"])
        self.assertEqual(original["unknown"][0][1], 1)
        # A client that omits the field must preserve earlier edits.
        omitted = {k: v for k, v in result.items() if k != "unknown"}
        self.assertEqual(self.store.save(dict(omitted, action="draft"))["unknown"][0], moved)

    def test_reject_invalid_zone_edits_before_writing(self):
        self.store.base = [dict(self.row, unknown=[[1, 1, 20, 20]])]
        for zones in ([], None, [[0, 0, 0, 4]], [[-1, 1, 3, 4]], [[[1, 1], [5, 5], [5, 1], [1, 5]]],
                      [[[1, 1], [2, 1], [3, 1], [2, 5]]], [[1, 3, [1, 2], 6]]):
            with self.subTest(zones=zones), self.assertRaises(ValueError):
                self.store.save(dict(self.row, action="draft", unknown=zones))
        self.assertFalse(self.store.state.exists())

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
        self.store.fixed = {"PT-001": "train"}
        self.store.base = [dict(self.row, split="train")]
        with self.assertRaisesRegex(ValueError, "Готово 0"):
            self.store.export(golden=True)
        self.assertFalse((self.root / "plantrace-golden.json").exists())

    def test_pilot_is_not_a_full_bundle(self):
        with self.assertRaisesRegex(ValueError, "30–50"):
            check(LABELS)
        with self.assertRaisesRegex(ValueError, "30–50"):
            check(self.pilot)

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


class ReviewedDataset(unittest.TestCase):
    def test_reference_set(self):
        path = Path("docs/quality/golden-dataset/cases.json")
        counts = check(path)
        rows = json.loads(path.read_text())
        self.assertEqual(set(counts), {"UC1", "UC2", "UC3"})
        self.assertEqual({r["split"] for r in rows}, {"dev", "blind"})
        for r in rows:
            with self.subTest(photo=r["id"]):
                self.assertTrue(r["edge"].strip())
                self.assertNotIn("note", r)
                self.assertTrue(all(not value or value.isdecimal()
                                    for value in (r["apartment"], r["source"], r["series"])))
