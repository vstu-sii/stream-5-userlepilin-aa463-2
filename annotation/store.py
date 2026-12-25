"""Read the original catalog, keep proposals separate from human edits."""

import csv
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from evals import checked_image, validate
from plantrace.engine import read_image
from train import labelled_pixels

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "docs/quality/pilot/labels.json"
UC = {"ok": "UC1", "review": "UC2", "retake": "UC3"}
TEXT = ("apartment", "source", "series", "edge", "note", "balcony")
EDITABLE = (*TEXT, "split", "expected", "boundary", "walls", "negative")


def review_queue(base):
    """Order proposals only. Never assign a split or approve a reference here."""
    dev = [r for r in base if r["split"] == "dev"]
    reserve = [r for r in base if r["split"] == "reserve"]
    # Give rarer outcomes a place, then sample ambiguous plans by stable file hash.
    counts = {k: sum(r["expected"] == k for r in reserve) for k in UC}
    reserve.sort(key=lambda r: (counts[r["expected"]], r["sha256"]))
    return [r["id"] for r in (dev + reserve)[:30]]


def write_json(path, value):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf8", delete=False) as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def simple(poly):
    n = len(poly)
    if n < 3 or len(set(map(tuple, poly))) != n:
        return False
    if not any(orient(poly[i - 2], poly[i - 1], poly[i]) for i in range(n)):
        return False
    for i, b in enumerate(poly):
        a = poly[i - 1]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = poly[j - 1], poly[j]
            if any(
                max(a[k], b[k]) < min(c[k], d[k]) or max(c[k], d[k]) < min(a[k], b[k])
                for k in (0, 1)
            ):
                continue
            if orient(a, b, c) * orient(a, b, d) <= 0 and orient(c, d, a) * orient(c, d, b) <= 0:
                return False
    return True


def zone_points(zone):
    """Read a draft rectangle or the four independent corners of an edited zone."""
    if not isinstance(zone, list) or len(zone) != 4:
        raise ValueError("У зоны должно быть четыре угла")
    if all(type(v) is int for v in zone):
        x, y, u, v = zone
        if x >= u or y >= v:
            raise ValueError("Пустая спорная зона")
        return [[x, y], [u, y], [u, v], [x, v]]
    return zone


def geometry(row, final):
    w, h = row["size"]

    def point(p):
        if not (
            isinstance(p, list)
            and len(p) == 2
            and all(type(c) is int and 0 <= c < limit for c, limit in zip(p, (w, h)))
        ):
            raise ValueError("Точка за пределами оригинала")

    for field in ("boundary", "walls", "negative"):
        if not isinstance(row[field], list) or len(row[field]) > 500:
            raise ValueError("Проверьте число точек и отрезков")
    for p in row["boundary"]:
        point(p)
    zones = row.get("unknown", [])
    if not isinstance(zones, list) or len(zones) > 500:
        raise ValueError("Проверьте число спорных зон")
    for zone in zones:
        corners = zone_points(zone)
        for p in corners:
            point(p)
        # Clockwise in photo coordinates. Reject folded or flattened corners.
        if any(orient(corners[i - 2], corners[i - 1], p) <= 0 for i, p in enumerate(corners)):
            raise ValueError("Углы спорной зоны пересекаются или лежат на одной линии")
    for a, b in row["walls"]:
        point(a)
        point(b)
        if a == b:
            raise ValueError("Нулевой отрезок стены")
    for x, y, u, v in row["negative"]:
        point([x, y])
        point([u, v])
        if u <= x or v <= y:
            raise ValueError("Пустая область помех")
    if row["expected"] == "retake":
        if row["boundary"]:
            raise ValueError("Для пересъёмки очистите контур")
    elif final and not simple(row["boundary"]):
        raise ValueError("Нужен замкнутый контур без повторов и самопересечений")


def check_groups(rows):
    groups = {}
    for row in rows:
        if row["split"] == "reserve":
            continue
        for field in ("apartment", "series", "source", "pixels"):
            value = " ".join(row[field].casefold().split())
            if not value:
                continue
            previous = groups.setdefault((field, value), row)
            if previous["split"] != row["split"] or field in ("apartment", "pixels"):
                if previous["id"] != row["id"]:
                    raise ValueError(
                        f"{row['id']} и {previous['id']} совпадают по {field}. Проверьте раздел и дубли."
                    )


class Store:
    def __init__(self, dataset, private, pilot=PILOT):
        self.dataset = dataset.resolve()
        self.private = private
        self.state = private / "decisions.json"
        with (self.dataset / "index.csv").open(encoding="utf-8-sig") as f:
            catalog = list(csv.DictReader(f))
        self.base = json.loads((private / "drafts.json").read_text())
        if [r["id"] for r in self.base] != [r["id"] for r in catalog]:
            raise ValueError("Черновики не совпадают с каталогом")
        self.fixed = {}
        self.files = {}
        seen = set()
        pilot_rows = {r["id"]: r for r in json.loads(pilot.read_text())}
        for idx, (r, item) in enumerate(zip(self.base, catalog), 1):
            key = r["id"]
            if key != f"PT-{idx:03d}" or r["approved"] or r["synthetic"]:
                raise ValueError("Нужны исходные неподтверждённые записи PT")
            if any(r[k] != item[k] for k in ("file", "sha256", "pixels")):
                raise ValueError(f"{key} не совпадает с index.csv")
            raw = checked_image(self.dataset / "index.csv", r)
            im = read_image(raw)
            digest = hashlib.sha256(im.tobytes()).hexdigest()
            if (
                len(raw) != int(item["size"])
                or im.size != (int(item["width"]), int(item["height"]))
                or digest != r["pixels"]
                or digest in seen
            ):
                raise ValueError(f"Дубль или повреждение {key}")
            seen.add(digest)
            if key in pilot_rows:
                old = pilot_rows.pop(key)
                if (
                    old["split"] != r["split"]
                    or read_image(checked_image(pilot, old)).tobytes() != im.tobytes()
                ):
                    raise ValueError(f"Не совпадает пилот {key}")
                self.fixed[key] = r["split"]
            elif r["split"] != "reserve":
                raise ValueError("Ожидался резерв")
            self.files[key] = self.dataset / r["file"]
        if pilot_rows:
            raise ValueError("В индексе отсутствуют примеры пилота")
        self.edits = json.loads(self.state.read_text()) if self.state.exists() else {}
        for original, r in zip(self.base, self.rows()):
            if any(
                r[k] != original[k] for k in ("id", "file", "size", "sha256", "pixels", "synthetic")
            ):
                raise ValueError(f"Изменилась привязка снимка {original['id']}")
            self.verify(r, r["approved"])
        check_groups(self.rows())

    def rows(self):
        return [self.edits.get(r["id"], r) for r in self.base]

    def verify(self, r, final):
        key = r["id"]
        fixed = self.fixed.get(key)
        if r["split"] not in ([fixed] if fixed else ["reserve", "dev", "blind"]):
            raise ValueError("Раздел пилота менять нельзя. Резерв не входит в обучение")
        if r["expected"] not in UC or r["uc"] != UC[r["expected"]]:
            raise ValueError("Проверьте сценарий")
        geometry(r, final)
        if not final:
            return
        if not r.get("reviewed_at") or type(r["approved"]) is not bool:
            raise ValueError("Нет записи о проверке человеком")
        if not r["edge"] or (
            r["expected"] != "retake" and r["balcony"] not in ["none", "excluded", "included"]
        ):
            raise ValueError("Укажите особенность снимка и решение о балконе")
        if r["split"] == "reserve":
            raise ValueError("Выберите dev или blind после проверки повторов")
        for field in ("apartment", "series", "source"):
            if r[field].lower() in {"-", "?", "unknown", "нет", "неизвестно"}:
                raise ValueError("Оставьте неизвестные коды пустыми")
        validate([r])
        raw = checked_image(self.dataset / "index.csv", r)
        if fixed == "train":
            if min(map(len, labelled_pixels(read_image(raw), r))) < 20:
                raise ValueError("Не хватает штрихов стен или помех для обучения")

    def save(self, body):
        old = next((r for r in self.rows() if r["id"] == body["id"]), None)
        if not old or old["version"] != body["version"]:
            raise ValueError("Версия изменилась. Обновите страницу")
        action = body["action"]
        if action not in ["draft", "approve"]:
            raise ValueError("Неизвестное действие")
        final = action == "approve"
        if final and (body.get("checked") is not True or body.get("groups") is not True):
            raise ValueError("Нужна личная проверка геометрии и групп")
        r = old | {k: body[k] for k in EDITABLE}
        if "unknown" in body:
            zones = body["unknown"]
            if not isinstance(zones, list) or len(zones) != len(old.get("unknown", [])):
                raise ValueError("Число спорных зон изменилось. Обновите страницу")
            r["unknown"] = zones
        for k in TEXT:
            if not isinstance(r[k], str) or len(r[k]) > 1200:
                raise ValueError("Проверьте текстовые поля")
            r[k] = r[k].strip()
        r.update(
            approved=final,
            visual_duplicate_check=final,
            walls_approved=final and r["split"] == "train",
            uc=UC[r["expected"]],
            version=old["version"] + 1,
            reviewed_at=datetime.now(timezone.utc).isoformat() if final else None,
        )
        self.verify(r, final)
        check_groups([r if x["id"] == r["id"] else x for x in self.rows()])
        new = self.edits | {r["id"]: r}
        write_json(self.state, new)
        self.edits = new
        return r

    def export(self, *, golden=False):
        rows = self.rows()
        check_groups(rows)
        if not golden and any(not r["approved"] for r in rows if r["id"] in self.fixed):
            raise ValueError("Сначала сверяем группы и разметку всех 21 использованных снимков")
        ready = [r for r in rows if r["approved"] and (not golden or r["split"] != "train")]
        for r in ready:
            self.verify(r, True)
        validate(ready)
        tests = [r for r in ready if r["split"] != "train"]
        if not 30 <= len(tests) <= 50 or set(r["uc"] for r in tests) != set(UC.values()):
            raise ValueError(f"Готово {len(tests)} проверочных пар. Нужны 30–50 с UC1, UC2 и UC3")
        if golden:
            if 3 * sum(r["uc"] in ("UC2", "UC3") for r in tests) < len(tests):
                raise ValueError("Проверьте, что не меньше трети пар покрывают UC2 или UC3")
            target = self.dataset / "plantrace-golden.json"
            write_json(target, tests)
            return target
        if 3 * sum(r["split"] == "blind" for r in ready) < len(ready):
            raise ValueError("Оставьте под blind хотя бы треть независимых квартир")
        target = self.dataset / "plantrace-reviewed.json"
        write_json(target, ready)
        return target
