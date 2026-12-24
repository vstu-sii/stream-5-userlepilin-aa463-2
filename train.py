"""Train from marked strokes on real photos. Only pilot.py uses provisional labels."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from evals import checked_image, validate
from plantrace.engine import read_image
from plantrace.vision import contrast, features, resize


def labelled_pixels(image, row):
    """Sample only labelled ink. Unknown ink and diagonal probes are ignored."""
    small = resize(image)
    scale = np.divide(small.size, image.size)
    dark = contrast(small)
    negative = Image.new("1", small.size)
    axes = [Image.new("1", small.size) for _ in range(2)]

    def scaled(points):
        xy = np.asarray(points, dtype=float)
        if xy.shape != (2, 2) or not ((xy >= 0) & (xy < image.size)).all():
            raise ValueError("invalid probe")
        return np.rint(xy * scale).astype(int)

    for x1, y1, x2, y2 in row["negative"]:
        if x1 >= x2 or y1 >= y2:
            raise ValueError("invalid negative box")
        ImageDraw.Draw(negative).rectangle(scaled([[x1, y1], [x2, y2]]).ravel().tolist(), 1)
    for line in row["walls"]:
        points = scaled(line)
        lengths = np.abs(points[1] - points[0])
        if max(lengths) < 12 or min(lengths) > max(lengths) * 0.1:
            continue
        target = axes[int(np.argmax(lengths))]
        ImageDraw.Draw(target).line(points.ravel().tolist(), 1, 7)
    neg = np.asarray(negative)
    pos = np.asarray(axes[0]) | np.asarray(axes[1])
    if (pos & neg).any():
        raise ValueError("contradictory labels")
    examples = [[], []]
    for i, a in enumerate((dark, dark.T)):
        x = features(a)
        for label, mask in enumerate((neg, np.asarray(axes[i]))):
            examples[label].append(x[a & (mask.T if i else mask)])
    return tuple(np.concatenate(group) for group in examples)


def fit_real(path):
    rows = json.loads(path.read_text())
    validate(rows)
    train = [r for r in rows if r["split"] == "train"]
    if not train:
        raise ValueError("no reviewed training photos")
    return fit_probes(path, train)


def fit_probes(path, train):
    """Separate low-level fitting from the approval policy for each experiment."""
    if not train or any(r["split"] != "train" or r.get("synthetic") is not False for r in train):
        raise ValueError("training split required")
    groups = []
    for row in train:
        image = read_image(checked_image(path, row))
        groups.extend(labelled_pixels(image, row))
    # Equal weight per apartment and class, without duplicating pixels.
    n = min(1500, min(map(len, groups)))
    if n < 20:
        raise ValueError("insufficient labelled ink in at least one photo")
    rng = np.random.default_rng(42)
    pairs = [(rng.choice(g, n, replace=False), np.full(n, i % 2)) for i, g in enumerate(groups)]
    return dict(beta=logistic(pairs), per_class_per_photo=n, train_ids=[r["id"] for r in train])


def logistic(pairs):
    x, y = (np.concatenate(items).astype(float) for items in zip(*pairs))
    x = np.column_stack((x, np.ones(len(x))))
    beta = np.zeros(x.shape[1])
    # Regularized Newton steps. Last column is the intercept.
    reg = np.diag([10.0] * (len(beta) - 1) + [0.0])
    for _ in range(12):
        p = 1 / (1 + np.exp(-x @ beta))
        h = (x.T * (p * (1 - p))) @ x + reg
        beta -= np.linalg.solve(h, x.T @ (p - y) + reg @ beta)
    return beta.round(5).tolist()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--real", required=True, type=Path, help="reviewed manifest with explicit train split")
    args = parser.parse_args()
    print(json.dumps(fit_real(args.real)))
