"""Private, read-only diagnostics. Never train on these development examples."""

import base64
import csv
import io
import json
import sys
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw

from plantrace.vision import predict, ink, resize
from plantrace.geometry import regions, close, reconstruct


def decode(uri):
    return Image.open(io.BytesIO(base64.b64decode(uri.split(",")[1]))).convert("L")


def polygon(size, points):
    im = Image.new("1", size)
    ImageDraw.Draw(im).polygon(
        [tuple(p) for p in np.rint(points).astype(int).tolist()], 1
    )
    return np.asarray(im)


def score(walls, v):
    h, w = walls.shape
    yy, xx = np.mgrid[-5:6, -5:6]
    disk = xx**2 + yy**2 <= 25
    hits = broken = false = 0
    for a, b in np.array(v["walls"]) * (768 / 576):
        n = int(np.ceil(np.linalg.norm(b - a)))
        x, y = np.rint(np.linspace(a, b, n + 1)).astype(int).T
        near = np.pad(walls, 5)[
            y[:, None] + 5 + yy[disk], x[:, None] + 5 + xx[disk]
        ].any(1)
        if near.mean() >= 0.8:
            hits += 1
            broken += int(np.diff(np.r_[-1, np.flatnonzero(near), n + 1]).max() > 10)
    for zone in v["negative"]:
        false += int(walls[polygon((w, h), np.array(zone) * (768 / 576))].mean() > 0.03)
    return hits, broken, false


def run(data, conditions):
    out = csv.writer(sys.stdout)
    out.writerow(["id", "condition", "method", "hits", "broken", "false", "iou", "ms"])
    for case, variants in data["cases"].items():
        for key, v in variants.items():
            if conditions and key not in conditions:
                continue
            image = decode(v["image"])
            size = decode(v["Phone"]["mask"]).size
            for method in ("Phone-stored", "CubiCasa-stored", "Ink", "Trace"):
                start = perf_counter()
                if method.endswith("-stored"):
                    mask = np.array(decode(v[method.split("-")[0]]["mask"])) > 127
                elif method == "Ink":
                    mask = ink(image.resize(size, Image.Resampling.BILINEAR))
                else:
                    mask = predict(resize(image, size))[0]
                elapsed = (
                    ""
                    if method.endswith("-stored")
                    else round((perf_counter() - start) * 1000, 1)
                )
                iou = ""
                if case in data["axes"] and v["walls"] == variants["original"]["walls"]:
                    ref = polygon(size, data["axes"][case]["ref"])
                    inside = (
                        reconstruct(mask)[0]
                        if method == "Trace"
                        else regions(close(mask, 3))[0]
                    )
                    iou = round((inside & ref).sum() / (inside | ref).sum(), 5)
                out.writerow([case, key, method, *score(mask, v), iou, elapsed])


if __name__ == "__main__":
    run(json.loads(Path(sys.argv[1]).read_text()), sys.argv[2:])
