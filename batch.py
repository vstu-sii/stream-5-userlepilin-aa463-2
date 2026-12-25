"""Private batch review. Never copy drawings or labels into the repository."""

import argparse
import hashlib
import json
from pathlib import Path

from plantrace.engine import LIMIT, InputError, analyze, read_image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    seen = {}
    for path in sorted(args.folder.iterdir()):
        if not path.is_file() or path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            continue
        with path.open("rb") as f:
            raw = f.read(LIMIT + 1)
        try:
            image = read_image(raw)
            digest = hashlib.sha256(image.tobytes() + str(image.size).encode()).hexdigest()
            if digest in seen:
                print(path.name, "duplicate", seen[digest])
                continue
            seen[digest] = path.name
            j, files = analyze(raw)
        except InputError as exc:
            print(path.name, exc)
            continue
        folder = args.out / digest[:16]
        folder.mkdir(mode=0o700)
        for name, data in files.items():
            (folder / name).write_bytes(data)
        j.update(file=path.name, sha256=hashlib.sha256(raw).hexdigest())
        (folder / "plan.json").write_text(json.dumps(j, ensure_ascii=False, indent=2))
        print(path.name, folder.name, j["status"], j["reasons"][0])
    print(len(seen), "unique pixel arrays")


if __name__ == "__main__":
    main()
