"""Bounded local capacity measurement on a dedicated Plantrace Compose project."""
import json
import math
import statistics
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from examples import photo
from plantrace.engine import VERSION

BASE = "http://127.0.0.1:8878"
KEYS = ("PT-002", "PT-015", "PT-014")


def now():
    return datetime.now(timezone.utc).isoformat()


def probe(key, raw):
    request = urllib.request.Request(BASE + "/v1/plans", raw, {"Content-Type": "image/webp"})
    start = time.perf_counter()
    status = "failed"
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.load(response)
            if data["report"]["model"] == VERSION:
                status = data["report"]["status"]
    except (OSError, ValueError, KeyError):
        pass
    return dict(id=key, status=status, ms=round(1000*(time.perf_counter()-start), 2))


def health():
    rows = []
    for _ in range(60):
        at = now()
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(BASE+"/health", timeout=4) as res:
                info = json.load(res)
                ready = info["ready"] and info["model"] == VERSION
        except (OSError, ValueError, KeyError):
            ready = False
        rows.append(dict(utc=at, ready=ready, ms=round(1000*(time.perf_counter()-start), 2)))
        time.sleep(max(0, 2-(time.perf_counter()-start)))
    return rows


def p95(rows):
    return sorted(r["ms"] for r in rows)[math.ceil(.95*len(rows))-1]


def measure():
    inputs = {key: photo(key) for key in KEYS}
    batches = []
    begin = now()
    with ThreadPoolExecutor(1) as monitor:
        observations = monitor.submit(health)
        for clients in (1, 2, 4, 6):
            start = time.perf_counter()
            with ThreadPoolExecutor(clients) as pool:
                futures = [pool.submit(probe, key, inputs[key]) for key in KEYS*6]
                rows = [f.result() for f in futures]
            duration = time.perf_counter()-start
            good = sum(r["status"] in ("ok","review","retake") for r in rows)
            metrics = dict(clients=clients, responses=good, rps=round(good/duration, 3),
                           median_ms=statistics.median(r["ms"] for r in rows), p95_ms=p95(rows),
                           within_budget=good == len(rows) and p95(rows) <= 2000)
            print(metrics, flush=True)
            batches.append(dict(metrics, samples=rows))
        checks = observations.result()
    return dict(start=begin, end=now(), batches=batches, health=checks,
                ready=sum(r["ready"] for r in checks), health_p95_ms=p95(checks))


if __name__ == "__main__":
    path = Path(sys.argv[1])
    if path.exists():
        raise SystemExit("Choose a fresh file")
    path.write_text(json.dumps(measure(), indent=2)+"\n")
