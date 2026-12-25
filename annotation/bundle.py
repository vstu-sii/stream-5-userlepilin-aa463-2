"""Prepare a private review copy, or verify an existing copy without running inference."""

import argparse
import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path

from evals import checked_image, validate
from pilot import LABELS, dataset
from plantrace.engine import encode, read_image

from .store import ROOT, UC, Store, simple, write_json


def check(path):
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not 30 <= len(rows) <= 50:
        raise ValueError("Нужны 30–50 подтверждённых пар")
    validate(rows)
    counts = Counter(r["uc"] for r in rows)
    if set(counts) != set(UC.values()) or 3 * (counts["UC2"] + counts["UC3"]) < len(rows):
        raise ValueError("Проверьте покрытие UC1–UC3 и долю трудных примеров")
    pilot = {}
    for item in dataset():
        raw = checked_image(LABELS, item)
        pixels = hashlib.sha256(read_image(raw).tobytes()).hexdigest()
        pilot[pixels] = (item["id"], item["split"])
    for r in rows:
        if r["split"] not in ("dev", "blind") or r["uc"] != UC[r["expected"]]:
            raise ValueError(f"{r['id']}: неверная выборка или сценарий")
        if not (r.get("pixels") and r.get("reviewed_at") and r.get("visual_duplicate_check") is True):
            raise ValueError(f"{r['id']}: отсутствует подтверждение проверки")
        if r["expected"] != "retake" and (
            not simple(r["boundary"]) or r.get("balcony") not in ("none", "included", "excluded")
        ):
            raise ValueError(f"{r['id']}: проверьте границу и балкон")
        if r["pixels"] in pilot and pilot[r["pixels"]] != (r["id"], r["split"]):
            raise ValueError(f"{r['id']}: пересечение с пилотом")
        checked_image(path, r)
    return dict(sorted(counts.items()))


def prepare():
    store = Store(ROOT.parent.parent / "dataset", ROOT.parent / "private/review")
    source = store.export(golden=True)
    rows = json.loads(source.read_text())
    groups = {k: {} for k in ("apartment", "series", "source")}
    keep = ("id", "size", "pixels", "split", "uc", "expected", "boundary", "balcony",
            "approved", "synthetic", "visual_duplicate_check", "version", "reviewed_at")
    with tempfile.TemporaryDirectory(dir=store.private) as folder:
        root = Path(folder)
        (root / "images").mkdir()
        records = []
        for row in rows:
            record = {key: row[key] for key in keep}
            # Use the short catalog category, never the free-form reviewer note.
            record["edge"] = next(r["edge"] for r in store.base if r["id"] == row["id"])
            for key, table in groups.items():
                value = " ".join(row[key].casefold().split())
                record[key] = table.setdefault(value, str(len(table) + 1)) if value else ""
            raw = encode(read_image(checked_image(source, row)))
            record["file"] = f"images/{row['id']}.png"
            record["sha256"] = hashlib.sha256(raw).hexdigest()
            (root / record["file"]).write_bytes(raw)
            records.append(record)
        manifest = root / "cases.json"
        write_json(manifest, records)
        check(manifest)
        output = store.private / ("golden-" + hashlib.sha256(manifest.read_bytes()).hexdigest()[:12])
        if not output.exists():
            root.rename(output)
    return output / "cases.json"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Проверка пар без запуска модели")
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--prepare", action="store_true", help="Локальная копия для просмотра")
    choice.add_argument("--check", type=Path, help="Проверить cases.json из копии репозитория")
    args = parser.parse_args()
    try:
        path = prepare() if args.prepare else args.check
        print(path, check(path))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))
