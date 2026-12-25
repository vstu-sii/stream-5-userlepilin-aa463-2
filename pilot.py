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
            if r["expected"] not in ("ok", "review", "retake") or bool(r["boundary"]) == (
                r["expected"] == "retake"
            ):
                raise ValueError("invalid reference")
        else:
            raise ValueError("no other split is allowed in the pilot")
    return rows


def measure(rows, beta, fallback=False):
    results = {}
    for row in rows:
        if row["split"] != "dev":
            continue
        raw = checked_image(LABELS, row)
        j, _ = analyze(raw, beta=beta, fallback=fallback)
        score = None
        if row["boundary"]:
            size = tuple(row["size"])
            score = (
                iou(polygon(size, j["contour"]), polygon(size, row["boundary"]))
                if j["contour"]
                else 0.0
            )
        results[row["id"]] = (j["status"], score, j["fallback"])
    return results


def main():
    rows = dataset()
    fit = fit_probes(LABELS, [r for r in rows if r["split"] == "train"])
    np.testing.assert_allclose(fit["beta"], vision.BETA, atol=1e-4)
    print("Exploratory only. No human-approved references.")
    print(json.dumps(fit))
    for name, beta, backup in [
        ("synthetic", vision.SYNTHETIC_BETA, False),
        ("real", fit["beta"], False),
        ("default", vision.BETA, True),
    ]:
        results = measure(rows, beta, backup)
        scores = [score for _, score, _ in results.values() if score is not None]
        if not scores:
            raise ValueError("no contours in dev")
        for key, (status, score, used) in results.items():
            print(
                name,
                key,
                status,
                round(score, 4) if score is not None else "-",
                "fallback" if used else "",
            )
        print(
            name,
            "mean IoU",
            round(float(np.mean(scores)), 4),
            "at least 0.85",
            sum(s >= 0.85 for s in scores),
            "/",
            len(scores),
        )


if __name__ == "__main__":
    main()
