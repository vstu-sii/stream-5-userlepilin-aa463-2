"""Reproducible, exploratory experiment on real plans with provisional labels."""

import hashlib
import json
from pathlib import Path

import numpy as np

from benchmark import polygon
from evals import checked_image
from plantrace import vision
from plantrace.engine import analyze, read_image
from plantrace.geometry import iou
from train import fit_probes

LABELS = Path(__file__).parent / "docs/quality/pilot/labels.json"


def dataset(path=LABELS):
    rows = json.loads(path.read_text(encoding="utf-8"))
    seen = set()
    hashes = set()
    for r in rows:
        key = r["id"]
        if key in seen or r["synthetic"] is not False or r["approved"] is not False:
            raise ValueError("expected unique provisional cases")
        seen.add(key)
        image = read_image(checked_image(path, r))
        digest = hashlib.sha256(image.tobytes()).digest()
        if digest in hashes:
            raise ValueError("duplicate pixels")
        hashes.add(digest)
        if r["split"] == "train":
            if not r["walls"] or not r["negative"]:
                raise ValueError("missing sparse labels")
        elif r["split"] == "dev":
            if r.get("uc") != {"ok": "UC1", "review": "UC2", "retake": "UC3"}.get(r["expected"]):
                raise ValueError("unexpected pilot scenario")
            if r["expected"] not in ("ok", "review", "retake") or bool(r["boundary"]) == (
                r["expected"] == "retake"
            ):
                raise ValueError("invalid reference")
        else:
            raise ValueError("no other split is allowed in the pilot")
    if sum(r["split"] == "train" for r in rows) != 10 or len(rows) != 21:
        raise ValueError("expected 10 training images and 11 development images")
    return rows


def measure(rows, beta):
    results = {}
    for row in rows:
        if row["split"] != "dev":
            continue
        raw = checked_image(LABELS, row)
        result, _ = analyze(raw, beta=beta)
        score = None
        if row["boundary"]:
            size = tuple(row["size"])
            score = (
                iou(polygon(size, result["contour"]), polygon(size, row["boundary"]))
                if result["contour"] else 0.0
            )
        results[row["id"]] = (result["status"], score)
    return results


def main():
    rows = dataset()
    fit = fit_probes(LABELS, [r for r in rows if r["split"] == "train"])
    np.testing.assert_allclose(fit["beta"], vision.BETA, atol=1e-4)
    print("Real photos, provisional labels. Development only. No human-approved ground truth.")
    print(json.dumps(fit))
    results = measure(rows, vision.BETA)
    scores = [v for _, v in results.values() if v is not None]
    if len(scores) != 10:
        raise ValueError("expected ten development contours")
    for key, (status, score) in results.items():
        print(key, status, round(score, 4) if score is not None else "—")
    print(f"mean IoU={np.mean(scores):.4f}, IoU>=0.85: {sum(s >= 0.85 for s in scores)}/{len(scores)}")


if __name__ == "__main__":
    main()
