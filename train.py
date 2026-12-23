"""Fit directional logistic regression on labelled synthetic scans, offline."""

import json

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from plantrace.vision import contrast, features


def sample(seed):
    rng = np.random.default_rng(seed)
    rand = rng.integers
    im = Image.new("L", (512, 384), int(rand(170, 256)))
    target = Image.new("1", im.size)
    pen = ImageDraw.Draw(im)
    fg = int(rand(10, 125))
    for _ in range(24):
        x, y = rand([0, 0], [460, 363]).tolist()
        pen.text(
            (x, y),
            f"{rand(1, 35)}.{rand(10)}",
            fg,
            font=ImageFont.load_default(int(rand(12, 26))),
        )
        if rand(2):
            pen.line((x, y + 10, x + int(rand(12, 55)), y + 10), fg, int(rand(1, 3)))
    for _ in range(6):
        x, y = rand([0, 0], [475, 340]).tolist()
        pen.rectangle((x, y, x + int(rand(15, 48)), y + int(rand(15, 40))), outline=fg)
    for _ in range(8):
        x, y = rand([0, 15], [435, 365]).tolist()
        w = int(rand(62, 350))
        thick = int(rand(1, 4))
        for dy in (0, int(rand(4, 17))):
            line = (x, y + dy, x + w, y + dy)
            pen.line(line, fg, thick)
            ImageDraw.Draw(target).line(line, 1, thick + 2)
    angle = rng.uniform(-3.5, 3.5)
    im = im.rotate(angle, Image.Resampling.BICUBIC, fillcolor=im.getpixel((0, 0)))
    target = target.rotate(angle)
    im = im.filter(ImageFilter.GaussianBlur(float(rng.uniform(0, 1.3))))
    noisy = np.asarray(im) + rng.normal(0, rng.uniform(0, 7), im.size[::-1])
    im = Image.fromarray(noisy.clip(0, 255).astype("uint8"))
    a = contrast(im)
    idx = rng.choice(a.sum(), min(2500, a.sum()), replace=False)
    return features(a)[a][idx], np.asarray(target)[a][idx]


def fit(n=64):
    pairs = [sample(i) for i in range(n)]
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
    print(json.dumps(fit()))
