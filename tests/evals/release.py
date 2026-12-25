"""Manual, one-time evaluation on the frozen release. Never run in PR CI."""
import argparse
import hashlib
import json
import platform
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy
import PIL

from baseline import CASES, check, checked_image, regressions, score, summarize
from plantrace.engine import VERSION, analyze

TAG = "v2.1.0-lab5"


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def release():
    sha = git("rev-parse", "HEAD")
    if sha != git("rev-parse", f"{TAG}^{{commit}}") or git("status", "--porcelain"):
        raise SystemExit("Use a clean checkout of the release tag")
    check(CASES)
    items = json.loads(CASES.read_text())
    if [sum(x["split"] == s for x in items) for s in ("dev", "blind")] != [11, 19]:
        raise SystemExit("Unexpected split sizes")
    rows = []
    for item in items:
        raw = checked_image(CASES, item)
        start = time.process_time()
        result, files = analyze(raw)
        cpu = 1000 * (time.process_time() - start)
        rows.append(dict(score(item, result, files), split=item["split"], cpu_ms=round(cpu, 3)))
    summary = {}
    for split in ("dev", "blind", "all"):
        subset = [r for r in rows if split == "all" or r["split"] == split]
        summary[split] = dict(summarize(subset), cpu_ms=sum(r["cpu_ms"] for r in subset)/len(subset))
    s = summary["all"]
    goals = dict(iou_coverage=s["iou_at_085"] >= .8 * s["usable"],
                 retake=s["valid_retakes"] >= .9 * s["retakes"] if s["retakes"] else None,
                 safe_ok=s["unsafe_ok"] == 0 if s["automatic"] else None,
                 p95=s["n"] == 30 and s["p95_ms"] <= 2000, north_star=None)
    return dict(utc=datetime.now(timezone.utc).isoformat(), tag=TAG, sha=sha, model=VERSION,
                platform=platform.system()+" "+platform.machine(), python=platform.python_version(),
                numpy=numpy.__version__, pillow=PIL.__version__,
                manifest_sha256=hashlib.sha256(CASES.read_bytes()).hexdigest(),
                goals=goals, dev_regressions=regressions(summary["dev"]), summary=summary, samples=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", type=Path, required=True, help="new output file")
    args = parser.parse_args()
    if args.once.exists():
        parser.error("Report already exists")
    result = release()
    with args.once.open("x") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(result["summary"], result["goals"])
