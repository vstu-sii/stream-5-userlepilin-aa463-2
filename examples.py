"""Select an existing real pilot input by ID without changing its pixels."""

import argparse
from pathlib import Path

from evals import checked_image
from pilot import LABELS, dataset


def photo(key):
    row = next((item for item in dataset() if item["id"] == key), None)
    if not row:
        raise ValueError("unknown pilot photo")
    return checked_image(LABELS, row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Копия реального WebP из пилота")
    parser.add_argument("id")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.suffix.lower() != ".webp":
        parser.error("Укажите новое имя с расширением .webp")
    raw = photo(args.id)
    with args.output.open("xb") as stream:
        stream.write(raw)
