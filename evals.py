"""Public contract fixtures and optional local, reviewed real pairs."""

import json
import sys
import hashlib
from pathlib import Path
import numpy as np
from examples import sample
from plantrace.engine import analyze, encode, read_image
from plantrace.geometry import iou
from benchmark import polygon

CASES = Path(__file__).parent / "docs/quality/golden-dataset/cases.json"


def validate(rows):
    seen = set()
    splits = {}
    for row in rows:
        if row["id"] in seen:
            raise ValueError("duplicate id")
        seen.add(row["id"])
        if row.get("synthetic") is True:
            continue
        if row.get("approved") is not True or row["split"] not in ("dev", "blind"):
            raise ValueError("review and split required")
        for field in ("apartment", "series", "source", "sha256"):
            value = row[field]
            if (
                not value
                or splits.setdefault((field, value), row["split"]) != row["split"]
            ):
                raise ValueError(f"empty or leaked {field}")
        if row["expected"] != "retake" and len(row["boundary"]) < 3:
            raise ValueError("missing boundary")


def run(path, split):
    rows = json.loads(path.read_text())
    validate(rows)
    scores = []
    errors = 0
    count = 0
    for row in rows:
        if row.get("synthetic") is True:
            if split != "synthetic":
                continue
            raw = encode(sample(row))
        else:
            if row["split"] != split:
                continue
            file = (path.parent / row["file"]).resolve()
            if not file.is_relative_to(path.parent.resolve()):
                raise ValueError("outside dataset")
            raw = file.read_bytes()
            if hashlib.sha256(raw).hexdigest() != row["sha256"]:
                raise ValueError("unexpected image")
        j, _ = analyze(raw)
        count += 1
        passed = j["status"] == row["expected"]
        if row.get("boundary"):
            size = read_image(raw).size
            pred = (
                polygon(size, j["contour"])
                if j["contour"]
                else np.zeros(size[::-1], bool)
            )
            score = iou(pred, polygon(size, row["boundary"]))
            scores.append(score)
            passed &= score >= row.get("min_iou", 0.85)
        if "cells" in row:
            passed &= j["cells"] == row["cells"]
        errors += int(not passed)
        print(
            row["id"],
            j["status"],
            round(scores[-1], 3) if row.get("boundary") else "-",
            "PASS" if passed else "FAIL",
        )
    print(f"{count - errors}/{count} {split}, errors={errors}")
    return 1 if errors or count == 0 else 0


if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.exit(run(CASES, "synthetic"))
    if len(sys.argv) != 3 or sys.argv[2] not in ("dev", "blind"):
        sys.exit("usage: python evals.py [local-manifest.json dev|blind]")
    sys.exit(run(Path(sys.argv[1]), sys.argv[2]))
