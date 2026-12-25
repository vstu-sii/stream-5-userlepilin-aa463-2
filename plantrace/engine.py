import base64
import io
import time

from PIL import Image, ImageDraw, ImageOps

from .geometry import iou, morph, outline, reconstruct, recover
from .vision import BETA, SYNTHETIC_BETA, layers, resize

VERSION = "trace-real-2"
LIMIT = 8 * 1024 * 1024


class InputError(ValueError):
    pass


def read_image(raw):
    if len(raw) > LIMIT:
        raise InputError("Файл больше 8 МиБ")
    try:
        with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as im:
            if im.width * im.height > 16_000_000 or max(im.size) > 8192:
                raise InputError("Изображение слишком большое")
            if getattr(im, "is_animated", False):
                raise InputError("Нужен один кадр")
            im = ImageOps.exif_transpose(im)
            if im.has_transparency_data:
                rgba = im.convert("RGBA")
                im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), rgba)
            clean = im.convert("RGB")
            clean.info.clear()
            return clean
    except InputError:
        raise
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise InputError("Не удалось прочитать PNG, JPEG или WebP") from exc


def encode(image):
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


def svg(size, contour, mask):
    w, h = size
    points = " ".join(f"{x},{y}" for x, y in contour)
    b64 = base64.b64encode(encode(mask)).decode()
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">'
        f'<mask id="ink"><image width="{w}" height="{h}" preserveAspectRatio="none" href="data:image/png;base64,{b64}"/></mask>'
        f'<rect width="{w}" height="{h}" mask="url(#ink)" fill="#22364d"/>'
        f'<polygon points="{points}" stroke="#0474dc" stroke-width="{max(w, h) / 320:.2f}" fill="none"/></svg>'
    )


def clipped(mask):
    """Substantial wall support along both opposite frame edges suggests a crop."""
    for axis in (mask, mask.T):
        threshold = len(axis) * 0.10
        if axis[:, :3].any(1).sum() > threshold and axis[:, -3:].any(1).sum() > threshold:
            return True
    return False


def trace(image, beta):
    mask, axes, info = layers(image, beta)
    area, stats = reconstruct(axes)
    if stats["cells"] < 2 and info["diagonal_pixels"]:
        combined, details = reconstruct(mask)
        if details["cells"] >= 2:
            area, stats = combined, details
    missing = (mask & ~morph(area, 28, True)).sum()
    info["recovered"] = False
    # Keep a credible primary contour. Only retry if the two scales disagree
    # on most of their union, or there are too few enclosed cells.
    uncertain = stats["cells"] < 2 or stats["stability"] < 0.5
    if uncertain and missing > 0.20 * mask.sum() and not clipped(mask):
        # A detached table must not replace the original flat. Require overlap.
        for strokes in (axes, mask):
            candidate, count, multiple = recover(strokes)
            if (
                count < 2
                or candidate.sum() <= 1.12 * area.sum()
                or (candidate & area).sum() < 0.65 * area.sum()
                or not outline(candidate)
            ):
                continue
            stats = dict(
                cells=count,
                multiple=multiple or stats["multiple"],
                stability=round(min(stats["stability"], iou(area, candidate)), 4),
                closure_px=19,
            )
            area = candidate
            info["recovered"] = True
    return mask, info, area, stats


def analyze(raw, *, beta=BETA, fallback=True):
    start = time.perf_counter()
    source = read_image(raw)
    w, h = source.size
    image = resize(source)
    mask, info, area, stats = trace(image, beta)
    polygon = outline(area)
    flags = []
    used_backup = False
    if (
        fallback
        and not clipped(mask)
        and (not polygon or stats["cells"] < 2 or area.mean() < 0.065)
    ):
        other, meta, fill, counts = trace(image, SYNTHETIC_BETA)
        path = outline(fill)
        if path and counts["cells"] >= 2 and fill.mean() >= 0.065 and not clipped(other):
            mask, info, area, stats, polygon = other, meta, fill, counts, path
            used_backup = True
    cells = stats["cells"]
    if min(w, h) < 160 or max(w, h) < 320 or max(w, h) > 4 * min(w, h):
        flags.append("Мало деталей. Снимите весь лист крупнее")
    if clipped(mask):
        flags.append("Стены упираются в противоположные края кадра. Снимите весь лист с полями")
    if mask.mean() > 0.25:
        flags.append("Слишком много штрихов. Уберите фон и тени")
    if not polygon or area.mean() < 0.065 or cells < 2:
        flags.append("Не выделены граница и перегородки. Снимите план целиком и в фокусе")
    if flags:
        status = "retake"
        polygon = []
    else:
        if used_backup:
            flags.append("Контур восстановлен резервным классификатором. Сверьте все комнаты")
        if info["recovered"]:
            flags.append(
                "Контур расширен по внутренним областям. Проверьте общие коридоры и лоджии"
            )
        if info["table"]:
            flags.append("Отделена сетка таблицы. Сверьте её с планом")
        if info["diagonal_pixels"] > 160:
            flags.append("Проверьте наклонные перегородки и выноски")
        if stats["multiple"]:
            flags.append("Есть отдельные области. Проверьте, что на листе одна квартира")
        if stats["stability"] < 0.93:
            flags.append("Граница зависит от замыкания. Проверьте разрывы и выступы")
        if abs(info["angle"]) > 7:
            flags.append("Велик наклон. Проверьте углы")
        if area[:8].any() or area[-8:].any() or area[:, :8].any() or area[:, -8:].any():
            flags.append("Контур близок к краю кадра")
        # A double outline or a dimension line can also bound a cell.
        if cells > 5 or cells < 3:
            flags.append("Сверьте число областей, балконы и перегородки")
        if (mask & ~morph(area, 28, True)).sum() > 0.08 * mask.sum():
            flags.append("Много линий за границей. Возможна потеря комнаты")
        status = "review" if flags else "ok"
        if not flags:
            flags.append("Контур устойчив. До экспорта сверьте проёмы с оригиналом")
    contour = [[round(x * w / image.width, 3), round(y * h / image.height, 3)] for x, y in polygon]
    visible = mask & morph(area, 10, True) if polygon else mask
    walls = Image.fromarray(visible)
    preview = source.copy()
    preview.thumbnail((1280, 1280))
    tint = (
        walls.resize(preview.size, Image.Resampling.NEAREST).convert("L").point(lambda x: x * 0.72)
    )
    preview.paste((225, 73, 28), mask=tint)
    if polygon:
        pts = [
            (x * preview.width / image.width, y * preview.height / image.height) for x, y in polygon
        ]
        ImageDraw.Draw(preview).line(pts + [pts[0]], fill=(0, 95, 233), width=4, joint="curve")
    full = walls.resize(source.size, Image.Resampling.NEAREST)
    files = {"mask.png": encode(full), "overlay.png": encode(preview)}
    if contour:
        files["plan.svg"] = svg(source.size, contour, walls).encode()
    report = dict(
        model=VERSION,
        fallback=used_backup,
        status=status,
        reasons=flags,
        source_px=[w, h],
        contour=contour,
        **info,
        **stats,
        elapsed_ms=round((time.perf_counter() - start) * 1000, 1),
    )
    return report, files
