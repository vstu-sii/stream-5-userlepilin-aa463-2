"""Build the read-only lab demo from fresh predictions on public development plans."""
import argparse
import base64
import html
import json
from pathlib import Path

from diagnostics import compare
from evals import checked_image
from pilot import LABELS, dataset
from plantrace.engine import VERSION, analyze


def points(vertices):
    return " ".join(f"{float(x):.2f},{float(y):.2f}" for x,y in vertices)


def card(row):
    raw = checked_image(LABELS,row)
    j,_ = analyze(raw)
    w,h = row['size']
    got,ref = j['contour'],row['boundary']
    metric = "Без контура"
    if ref:
        score, missing, extra = compare((w,h), ref, got)
        metric = (f"IoU {score:.3f}<br>Пропущено {missing:.1%}<br>"
                  f"Лишняя площадь {extra:.1%}<br><small>От площади разметки</small>")
    status = {"ok":"Черновик","review":"Проверить","retake":"Переснять"}[j["status"]]
    description = html.escape(row["note"])
    message = html.escape(" ".join(j["reasons"]))
    return f"""<section>
    <div class="paper"><svg viewBox="0 0 {w} {h}" role="img" aria-label="План {row['id']}">
    <image width="{w}" height="{h}" href="data:image/webp;base64,{base64.b64encode(raw).decode()}"/>
    <polygon class="ref" points="{points(ref)}"/>
    <polygon class="pred" points="{points(got)}"/></svg></div>
    <aside><small>{row['id']} · {w} × {h} px</small>
    <h2>{status}</h2><p>{description}</p>
    <strong>{metric}</strong><p>{message}</p></aside></section>"""


def render():
    rows = [r for r in dataset() if r['split']=='dev']
    options=''.join(f'<option>{r["id"]}</option>' for r in rows)
    cards=''.join(card(r) for r in rows)
    return """<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Plantrace · Контуры квартир</title>
<style>
*{box-sizing:border-box}body{max-width:1120px;padding:24px;margin:auto;font:16px/1.48 system-ui;color:#20242f}
header,nav,footer{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap}
header{border-bottom:1px solid #dfe1e6;padding-bottom:15px}header b{font-size:23px;letter-spacing:-.9px}
small,footer{font-size:14px;color:#565e71}h1{font-size:clamp(29px,4vw,47px);letter-spacing:-.04em;margin:28px 0 0}
p{margin:8px 0 20px;max-width:720px}nav{justify-content:flex-start;padding:12px 0 18px}
select{font:inherit;color:inherit;background:white;padding:8px 14px;border:1px solid #c8cbd1;border-radius:8px}
input{width:17px;height:17px;vertical-align:-3px;accent-color:#1758e7}#b{accent-color:#a32977}
section{display:none;grid-template-columns: minmax(0,1fr) 280px;gap:28px}section:first-of-type{display:grid}
.paper{background:#f1f3f6;border-radius:14px;overflow:hidden}svg{display:block;width:100%;height:55vh}
polygon{fill:none;stroke-width:3;vector-effect:non-scaling-stroke;stroke-linejoin:round}
.pred{stroke:#1758e7;fill:#1758e71a}.ref{stroke:#a32977;stroke-dasharray:6 4}
body:has(#a:not(:checked)) .pred,body:has(#b:not(:checked)) .ref{display:none}
aside{padding:10px 0}h2{font-size:28px;letter-spacing:-.04em;margin:6px 0}strong{font-variant-numeric:tabular-nums;color:#124ece}
footer{padding-top:20px}a{color:#174fb5}@media(max-width:720px){body{padding:16px}section{grid-template-columns:1fr;gap:6px}svg{height:44vh}}
</style><header><b>Plantrace</b><small>ЛР1 · """+VERSION+"""</small></header>
<h1>Граница квартиры</h1><p>Сравните прогноз с предварительной разметкой на 11 реальных планах. Результаты рассчитаны при сборке страницы.</p>
<nav><select aria-label="Снимок">"""+options+"""</select>
<label style="color:#1758e7"><input id="a" type="checkbox" checked> Прогноз</label>
<label style="color:#a32977"><input id="b" type="checkbox" checked> Черновая разметка</label></nav>
<main>"""+cards+"""</main>
<footer><span>IoU показывает долю пересечения площадей в их объединении. Для обмеров схема не подходит.</span>
<a href="https://github.com/vstu-sii/stream-5-userlepilin-aa463-2/pull/1">Код эксперимента ↗</a></footer>
<script>const picker=document.querySelector('select');
function show(){document.querySelectorAll('section').forEach((el,i)=>el.style.display=i===picker.selectedIndex?'grid':'none')}
picker.onchange=show;show()</script></html>"""


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("out",type=Path)
    out=parser.parse_args().out
    out.mkdir(exist_ok=True,parents=True)
    (out/"index.html").write_text(render(),encoding="utf-8")
    (out/"health.json").write_text(json.dumps(dict(service="Plantrace",model=VERSION,kind="static-demo")))
