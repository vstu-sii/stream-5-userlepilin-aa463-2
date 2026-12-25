"""Extend the measured range when p95 is still under 2 s at six clients."""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tests.evals.load import KEYS, now, p95, photo, probe

if __name__ == "__main__":
    out = Path(sys.argv[1])
    if out.exists():
        raise SystemExit("Choose a fresh file")
    inputs = {k: photo(k) for k in KEYS}
    report = []
    for clients in (8, 10):
        utc = now()
        start = time.perf_counter()
        with ThreadPoolExecutor(clients) as pool:
            pending = [pool.submit(probe, key, inputs[key]) for key in KEYS*6]
            rows = [p.result() for p in pending]
        seconds = time.perf_counter() - start
        good = sum(r["status"] in ("ok", "review", "retake") for r in rows)
        report.append(dict(utc=utc, clients=clients, p95_ms=p95(rows), responses=good,
                           rps=round(good/seconds, 3), samples=rows))
    out.write_text(json.dumps(report, indent=2)+"\n")
