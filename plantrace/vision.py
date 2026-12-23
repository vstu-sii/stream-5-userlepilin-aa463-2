"""Directional line evidence at a canonical long side of 768 pixels."""

import numpy as np
from PIL import Image, ImageFilter

from .geometry import extreme


def resize(image, size=None):
    if size is None:
        size = tuple(max(1, round(n * 768 / max(image.size))) for n in image.size)
    return image.convert("L").resize(size, Image.Resampling.LANCZOS)


def mean(a, radius):
    s = np.pad(a, ((0, 0), (radius + 1, radius))).cumsum(1, dtype=np.int32)
    k = 2 * radius + 1
    return (s[:, k:] - s[:, :-k]).astype("f") / k


def ink(image):
    dark = (
        np.asarray(image, dtype="f")
        < np.asarray(image.filter(ImageFilter.BoxBlur(16))) - 35.0
    )

    def runs(a):
        return extreme(mean(a, 10) == 1, 10, 1, True)

    return runs(dark) | runs(dark.T).T


def contrast(image):
    a = np.asarray(image, dtype="f")
    local = np.asarray(image.filter(ImageFilter.BoxBlur(12)), dtype="f")
    diff = local - a
    return diff > np.clip(np.percentile(diff, 98) * 0.22, 8, 36)


def support(a):
    # Allow for residual roll and slight perspective across a line.
    return [mean(extreme(a, r, 0, True), k) for r, k in ((1, 12), (2, 26), (4, 55))]


def spread(a, radius):
    """Sliding maximum via prefix and suffix maxima in blocks."""
    width = 2 * radius + 1
    n = a.shape[1]
    padded = np.pad(a, ((0, 0), (radius, radius + (-n - 2 * radius) % width)))
    chunks = padded.reshape(len(a), -1, width)
    pre = np.maximum.accumulate(chunks, 2).reshape(padded.shape)
    post = np.maximum.accumulate(chunks[:, :, ::-1], 2)[:, :, ::-1].reshape(
        padded.shape
    )
    return np.maximum(pre[:, width - 1 : width - 1 + n], post[:, :n])


def features(a):
    s, m, long = support(a)
    return np.stack((s, m, long, spread(s, 11), spread(m, 24), spread(long, 50)), -1)


SYNTHETIC_BETA = [4.756, -1.29764, 0.912, 8.1645, 12.96474, 9.22812, -31.0644]


# Fitted on the ten training images in docs/quality/pilot, verified in CI.
BETA = [1.32446, 1.55391, 4.03375, 0.56322, 2.26119, 5.6185, -10.93299]


def classify(a, beta=BETA):
    x = features(a)[a]
    return x @ np.array(beta[:-1], dtype="f") + beta[-1]


def segment(image, beta=BETA):
    dark = contrast(image)

    def directional(a):
        res = np.zeros_like(a)
        res[a] = classify(a, beta) > -1.0
        return res

    return directional(dark) | directional(dark.T).T


def deskew_angle(dark):
    """Estimate dominant orthogonal directions by projection concentration."""
    y, x = np.nonzero(dark)
    if len(x) < 400:
        return 0.0
    step = max(1, len(x) // 28000)
    x, y = x[::step], y[::step]

    def energy(values):
        bins = np.bincount(np.rint(values + 1000).astype(int))
        return float(bins @ bins)

    def score(angle):
        a = np.deg2rad(angle)
        c, s = np.cos(a), np.sin(a)
        return energy(c * x + s * y) + energy(c * y - s * x)

    best = max(range(-15, 16), key=score)
    best = max(np.arange(best - 0.75, best + 1, 0.25), key=score)
    return float(best) if abs(best) >= 2 and score(best) > score(0) * 1.06 else 0.0


def predict(image, beta=BETA):
    angle = deskew_angle(contrast(image))
    if not angle:
        return segment(image, beta), {"angle": 0.0}
    framed = Image.fromarray(np.pad(np.array(image), 128, mode="edge"))
    rot = framed.rotate(angle, Image.Resampling.BICUBIC, fillcolor=255)
    aligned = Image.fromarray(segment(rot, beta))
    original = np.asarray(aligned.rotate(-angle))[128:-128, 128:-128]
    return original, {"angle": angle}
