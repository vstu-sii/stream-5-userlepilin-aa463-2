"""Public contract fixtures and optional local, reviewed real pairs."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np

from benchmark import polygon
from examples import sample
from plantrace.engine import analyze, encode, read_image
from plantrace.geometry import iou

CASES = Path(__file__).parent / "docs/quality/golden-dataset/cases.json"


def validate(rows):
    seen = set()
    splits = {}
    apartments = set()
    hashes = set()
    pixels = set()
    for row in rows:
        if row["id"] in seen:
            raise ValueError("duplicate id")
        seen.add(row["id"])
        if row.get("synthetic") is True:
            continue
        if row.get("approved") is not True or row.get("split") not in ("train", "dev", "blind"):
            raise ValueError("review and split required")
        if row["expected"] not in ("ok", "review", "retake"):
            raise ValueError("invalid expected status")
        if row["split"] == "train" and (
            row.get("walls_approved") is not True or row["expected"] == "retake"
        ):
            raise ValueError("training requires reviewed wall labels on a usable photo")
        if row.get("pixels"):
            if row["pixels"] in pixels:
                raise ValueError("duplicate decoded pixels")
            pixels.add(row["pixels"])
        apartment = " ".join(str(row["apartment"]).casefold().split())
        if apartment and apartment in apartments:
            raise ValueError("one photo per apartment")
        if apartment:
            apartments.add(apartment)
        if row["sha256"] in hashes:
            raise ValueError("duplicate photo")
        hashes.add(row["sha256"])
        for field in ("apartment", "series", "source", "sha256"):
            value = row[field]
            # Missing provenance stays missing. A visual review is weaker than
            # verified listing IDs and never replaces either file fingerprint.
            if field != "sha256" and value == "" and row.get("visual_duplicate_check") is True:
                if not row.get("pixels") or not row.get("reviewed_at"):
                    raise ValueError("visual check needs pixel hash and review timestamp")
                continue
            if (
                not isinstance(value, str)
                or not value.strip()
                or splits.setdefault((field, " ".join(value.casefold().split())), row["split"])
                != row["split"]
            ):
                raise ValueError(f"empty or leaked {field}")
        if row["expected"] == "retake" and row.get("boundary"):
            raise ValueError("retake must have no reference contour")
        if row["expected"] != "retake" and len(row["boundary"]) < 3:
            raise ValueError("missing boundary")


def checked_image(path, row):
    file = (path.parent / row["file"]).resolve()
    if not file.is_relative_to(path.parent.resolve()):
        raise ValueError("outside dataset")
    raw = file.read_bytes()
    if hashlib.sha256(raw).hexdigest() != row["sha256"]:
        raise ValueError("unexpected image")
    image = read_image(raw)
    if row.get("pixels") and hashlib.sha256(image.tobytes()).hexdigest() != row["pixels"]:
        raise ValueError("unexpected pixel content")
    w, h = image.size
    if row.get("size", [w, h]) != [w, h]:
        raise ValueError("unexpected dimensions")
    if row.get("boundary"):
        points = np.asarray(row["boundary"], dtype=float)
        if points.shape != (len(points), 2) or not ((points >= 0) & (points < [w, h])).all():
            raise ValueError("boundary outside image")
        x, y = points.T
        if abs(x @ np.roll(y, 1) - y @ np.roll(x, 1)) < 1:
            raise ValueError("degenerate boundary")
    return raw


def run(path, split, **inference):
    rows = json.loads(path.read_text())
    validate(rows)
    scores = []
    errors = 0
    retakes = correct_retakes = 0
    count = matching = 0
    by_uc = {}
    for row in rows:
        if row.get("synthetic") is True:
            if split != "synthetic":
                continue
            raw = encode(sample(row))
        else:
            if row["split"] != split:
                continue
            raw = checked_image(path, row)
        j, _ = analyze(raw, **inference)
        count += 1
        passed = j["status"] == row["expected"]
        matching += int(passed)
        if row["expected"] == "retake":
            retakes += 1
            correct_retakes += int(passed)
        if row.get("boundary"):
            size = read_image(raw).size
            pred = polygon(size, j["contour"]) if j["contour"] else np.zeros(size[::-1], bool)
            score = iou(pred, polygon(size, row["boundary"]))
            scores.append(score)
            passed &= score >= row.get("min_iou", 0.85)
        if "cells" in row:
            passed &= j["cells"] == row["cells"]
        if split != "synthetic":
            uc = row.get("uc", row["expected"])
            tallies = by_uc.setdefault(uc, [0, 0])
            tallies[0] += int(passed)
            tallies[1] += 1
        errors += int(not passed)
        print(
            row["id"],
            j["status"],
            round(scores[-1], 3) if row.get("boundary") else "-",
            "PASS" if passed else "FAIL",
        )
    print(f"{count - errors}/{count} {split}, errors={errors}")
    if split != "synthetic":
        print(f"matching statuses: {matching}/{count}")
        for uc, (n, total) in sorted(by_uc.items()):
            print(f"{uc} status + geometry: {n}/{total}")
        if scores:
            print(
                f"mean IoU={np.mean(scores):.3f}, IoU>=0.85: {sum(s >= 0.85 for s in scores)}/{len(scores)}"
            )
        print(
            f"correct retakes: {correct_retakes}/{retakes}" if retakes else "no retake references"
        )
    return 1 if errors or count == 0 else 0


if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.exit(run(CASES, "synthetic"))
    if len(sys.argv) != 3 or sys.argv[2] not in ("dev", "blind", "compare"):
        sys.exit("usage: python evals.py [manifest.json dev|blind|compare]")
    path = Path(sys.argv[1])
    if sys.argv[2] == "compare":
        from plantrace import vision
        from train import fit_real

        candidate = fit_real(path)
        print("Baseline · dev")
        run(path, "dev", beta=vision.SYNTHETIC_BETA, fallback=False)
        print("Candidate · dev", json.dumps(candidate))
        sys.exit(run(path, "dev", beta=candidate["beta"], fallback=False))
    sys.exit(run(path, sys.argv[2]))
