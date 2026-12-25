"""Report missing and excess area relative to the same reference polygon."""

from benchmark import polygon
from evals import checked_image
from pilot import LABELS, dataset
from plantrace.engine import analyze
from plantrace.geometry import iou


def compare(size, reference, predicted):
    target = polygon(size, reference)
    area = int(target.sum())
    if not area:
        raise ValueError("Empty annotation")
    if not predicted:
        return 0.0, 1.0, 0.0
    result = polygon(size, predicted)
    missing = int((target & ~result).sum()) / area
    excess = int((result & ~target).sum()) / area
    return iou(target, result), missing, excess


def report():
    rows = dataset()
    count = retakes = 0
    print("dev draft    IoU   missing   excess   status")
    for row in rows:
        if row["split"] != "dev":
            continue
        result, _ = analyze(checked_image(LABELS, row))
        name = row["id"]
        if row.get("expected") == "retake":
            if result["status"] != "retake" or result["contour"]:
                raise ValueError(f"{name} should have requested a new scan")
            print(f"{name:10}     —         —        —   retake")
            retakes += 1
            continue
        target = row["boundary"]
        if len(target) < 3:
            raise ValueError(f"{name} has no usable reference")
        score, missing, extra = compare(result["source_px"], target, result["contour"])
        print(f"{name:10} {score:.4f} {missing:8.1%} {extra:8.1%}   {result['status']}")
        count += 1
    if (count, retakes) != (10, 1):
        raise ValueError(f"Expected 10 polygons and one rejection, got {count}, {retakes}")


if __name__ == "__main__":
    report()
