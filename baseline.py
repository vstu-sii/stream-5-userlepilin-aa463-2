"""Reproducible development baseline on approved photos. Never infer on blind."""
import argparse
import hashlib
import json
import math
import platform
import statistics
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import PIL

from annotation.bundle import check
from benchmark import polygon
from evals import checked_image
from plantrace.engine import VERSION, analyze
from plantrace.vision import BETA

ROOT = Path(__file__).resolve().parent
CASES = ROOT / "docs/quality/golden-dataset/cases.json"
MIN_IOU = 0.85


def score(item, result, files):
    status = result["status"]
    case = dict(id=item["id"], uc=item["uc"], edge=item["edge"],
                expected=item["expected"], actual=status, size=item["size"],
                elapsed_ms=result["elapsed_ms"], llm_calls=0, tokens=0,
                svg="plan.svg" in files, reasons=result["reasons"])
    case["status_ok"] = status == item["expected"]
    if item["boundary"]:
        size = tuple(item["size"])
        ref = polygon(size, item["boundary"])
        pred = polygon(size, result["contour"]) if result["contour"] else np.zeros_like(ref)
        union = (pred | ref).sum()
        case.update(iou=float((pred & ref).sum() / union),
                    missed=float((ref & ~pred).sum() / ref.sum()),
                    excess=float((pred & ~ref).sum() / ref.sum()))
        case["passed"] = case["status_ok"] and case["svg"] and case["iou"] >= MIN_IOU
    else:
        case["passed"] = case["status_ok"] and not case["svg"] and not result["contour"]
    return case


def collect():
    check(CASES)
    samples = []
    for item in json.loads(CASES.read_text()):
        if item["split"] != "dev":
            continue
        raw = checked_image(CASES, item)
        result, files = analyze(raw)
        samples.append(score(item, result, files))
    return samples


def summarize(samples):
    scores = [r["iou"] for r in samples if "iou" in r]
    times = sorted(r["elapsed_ms"] for r in samples)
    retakes = [r for r in samples if r["expected"] == "retake"]
    return dict(n=len(samples), usable=len(scores), mean_iou=statistics.mean(scores),
                iou_at_085=sum(i >= MIN_IOU for i in scores),
                status_matches=sum(r["status_ok"] for r in samples),
                passed=sum(r["passed"] for r in samples), retakes=len(retakes),
                valid_retakes=sum(r["passed"] for r in retakes),
                unsafe_ok=sum(r["actual"] == "ok" and not r["passed"] for r in samples),
                automatic=sum(r["actual"] == "ok" for r in samples),
                median_ms=statistics.median(times), p95_ms=times[math.ceil(.95 * len(times)) - 1],
                llm_calls=sum(r["llm_calls"] for r in samples), tokens=sum(r["tokens"] for r in samples))


def regressions(s):
    # Regression floor for the frozen dev set. Product targets are tracked separately.
    checks = {
        "dev coverage": (s["n"], s["usable"], s["retakes"]) == (11, 10, 1),
        "mean IoU >= 0.77": s["mean_iou"] >= .77,
        "at least 5 usable contours reach 0.85": s["iou_at_085"] >= 5,
        "at least 10 expected statuses": s["status_matches"] >= 10,
        "retake contract": s["valid_retakes"] == s["retakes"],
        "no wrong automatic acceptance": s["unsafe_ok"] == 0,
    }
    return [name for name, passed in checks.items() if not passed]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--gate", action="store_true")
    args = parser.parse_args()
    samples = collect()
    summary = summarize(samples)
    errors = regressions(summary)
    sources = ["baseline.py", "benchmark.py", "evals.py", "plantrace/engine.py",
               "plantrace/vision.py", "plantrace/geometry.py"]
    report = dict(time_utc=datetime.now(timezone.utc).isoformat(), split="dev",
                  model=VERSION, weights=BETA, min_iou=MIN_IOU,
                  python=platform.python_version(), numpy=np.__version__, pillow=PIL.__version__,
                  platform=platform.system() + " " + platform.machine(),
                  manifest_sha256=hashlib.sha256(CASES.read_bytes()).hexdigest(),
                  source_sha256={p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in sources},
                  summary=summary, regressions=errors, samples=samples)
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    for r in samples:
        print(r["id"], r["expected"], r["actual"], round(r.get("iou", 0), 4), r["passed"])
    print(summary)
    if args.gate and errors:
        raise SystemExit(", ".join(errors))


if __name__ == "__main__":
    main()
