import argparse
import json
from pathlib import Path

from .engine import LIMIT, InputError, analyze


def main():
    parser = argparse.ArgumentParser(description="Схема одной квартиры по фото")
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path, help="Новая папка результата")
    args = parser.parse_args()
    try:
        with args.input.open("rb") as f:
            report, files = analyze(f.read(LIMIT + 1))
        args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
        for name, raw in files.items():
            (args.output / name).write_bytes(raw)
        (args.output / "plan.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
        )
    except (InputError, OSError) as exc:
        parser.error(str(exc))
    print(report["status"], report["elapsed_ms"], "ms", *report["reasons"])


if __name__ == "__main__":
    main()
