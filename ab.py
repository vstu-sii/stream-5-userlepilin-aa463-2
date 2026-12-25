"""Paired dev-only comparison. See docs/experiments/lab4.md for the frozen rule."""
import hashlib
import json
import platform
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from baseline import CASES, check, checked_image, regressions, score, summarize
from plantrace.engine import VERSION, analyze

SIDES = {"A": 768, "B": 704}


def decision(a, b):
    return {
        "cpu": b["cpu_ms"] <= .9 * a["cpu_ms"],
        "p95": b["p95_ms"] <= a["p95_ms"],
        "quality": all(b[k] >= a[k] for k in ("mean_iou", "status_matches", "passed")),
        "safe": b["unsafe_ok"] == 0,
        "gates": not regressions(b),
    }


def compare():
    check(CASES)
    dev = [r for r in json.loads(CASES.read_text()) if r["split"] == "dev"]
    inputs = [(r, checked_image(CASES, r)) for r in dev]
    for side in SIDES.values():
        analyze(inputs[0][1], long_side=side)
    rows = []
    for turn in range(2):
        for i, (item, raw) in enumerate(inputs):
            for key in ("AB" if (turn + i) % 2 == 0 else "BA"):
                start = time.process_time()
                result, files = analyze(raw, long_side=SIDES[key])
                cost = round((time.process_time() - start) * 1000, 3)
                row = score(item, result, files)
                rows.append(dict(row, variant=key, repeat=turn + 1, cpu_ms=cost))
    summaries = {}
    for key in SIDES:
        runs = [r for r in rows if r["variant"] == key]
        unique = runs[:len(inputs)]
        for first, second in zip(unique, runs[len(inputs):], strict=True):
            for field in ("id", "actual", "iou", "passed"):
                if first.get(field) != second.get(field):
                    raise RuntimeError(f"unstable {key} {first['id']} {field}")
        s = summarize(unique)
        s["cpu_ms"] = statistics.mean(r["cpu_ms"] for r in runs)
        timing = summarize(runs)
        for field in ("p95_ms", "median_ms"):
            s[field] = timing[field]
        summaries[key] = s
    criteria = decision(summaries["A"], summaries["B"])
    return dict(utc=datetime.now(timezone.utc).isoformat(), platform=platform.platform(),
                model=VERSION, sides=SIDES, split="dev", repeats=2,
                manifest_sha256=hashlib.sha256(CASES.read_bytes()).hexdigest(),
                summary=summaries, criteria=criteria, choice="B" if all(criteria.values()) else "A",
                samples=rows)


if __name__ == "__main__":
    report = compare()
    Path("docs/experiments/ab-dev.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n")
    print(report["summary"], report["criteria"], report["choice"])
