"""Private, offline review sheet, outside the Git checkout."""

import base64
import html
import json
from pathlib import Path
import sys
import numpy as np
from PIL import Image, ImageDraw
from plantrace.engine import analyze, read_image, encode
from plantrace.geometry import iou
from plantrace.vision import resize
from benchmark import polygon


def png(raw):
    return "data:image/png;base64," + base64.b64encode(raw).decode()


def sheet(snapshot):
    axes = json.loads(snapshot.read_text())["axes"]
    cards = []
    for key in ("R2", "R3", "R4", "R5"):
        a = axes[key]
        raw = base64.b64decode(a["image"].split(",")[1])
        im = read_image(raw)
        j, files = analyze(raw)
        scale = np.array(resize(im).size) / im.size
        size = resize(im).size
        predicted = np.array(j["contour"]).reshape(-1, 2) * scale
        score = (
            iou(polygon(size, predicted), polygon(size, a["ref"]))
            if len(predicted)
            else 0
        )
        print(key, round(score, 4), j["status"], j["elapsed_ms"])
        manual = Image.new("RGBA", im.size)
        points = [tuple(p) for p in (np.array(a["ref"]) / scale).tolist()]
        ImageDraw.Draw(manual).line(points + [points[0]], (170, 0, 180, 255), 5)
        cards.append(f"""<section><h2>{key} · {j["status"]} · IoU {score:.3f}</h2>
        <div><img src="{png(encode(im))}"><img class="cv" src="{png(files["overlay.png"])}">
        <img class="ref" src="{png(encode(manual))}"></div>
        <p>{html.escape(". ".join(j["reasons"]))}</p></section>""")
    return (
        """<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
    <title>Plantrace · Проверка границ</title>
    <style>body{font:16px system-ui;margin:auto;max-width:1350;padding:16px;color:#192034}
    header{position:sticky;top:0;background:white;z-index:2;padding:10px 0;border-bottom:1px solid #ccc}
    label{display:inline-block;margin:5px 16px 5px 0}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(520px,100%),1fr));gap:22px}
    div{position:relative}img{width:100%;display:block}img+img{position:absolute;inset:0;height:100%}
    body:has(#cv:not(:checked)) .cv,body:has(#ref:not(:checked)) .ref{display:none}
    section{break-inside:avoid}h2{font-size:18px}</style>
    <h1>Проверка границ квартиры</h1>
    <p>Проверьте нижний выступ R3, нишу с ванной R4 и верхний правый выступ R5.
    Отключите оба слоя, чтобы увидеть исходник. Черновая разметка требует подтверждения.</p>
    <header><label><input id="cv" type="checkbox" checked>Синий контур и оранжевые штрихи модели</label>
    <label><input id="ref" type="checkbox">Фиолетовый черновой контур</label></header>
    <main>"""
        + "".join(cards)
        + "</main></html>"
    )


if __name__ == "__main__":
    with Path(sys.argv[2]).open("x", encoding="utf-8") as f:
        f.write(sheet(Path(sys.argv[1])))
