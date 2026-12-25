"""Single-user development adapter for CLI inference."""

import base64
import json
import os
import sqlite3
import time
import sys
import urllib.request
import uuid
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, make_server

from database import record
from plantrace.engine import LIMIT, VERSION, InputError, analyze


class LocalRequestHandler(WSGIRequestHandler):
    # The single WSGI worker must not wait indefinitely on an idle connection.
    timeout = 2


def trace(run_id, operation, started, outcome):
    """Emit one span without request bytes, file names or text from the plan."""
    print(json.dumps(dict(trace_id=run_id, span=operation, model=VERSION, outcome=outcome,
                          duration_ms=round(1000 * (time.perf_counter() - started), 3),
                          llm_calls=0, tokens=0)), file=sys.stderr, flush=True)


def app(env, start):
    def reply(status, data):
        html = isinstance(data, bytes)
        content = data if html else json.dumps(data, ensure_ascii=False).encode()
        start(
            status,
            [
                ("Content-Type", ("text/html" if html else "application/json") + "; charset=utf-8"),
                ("Content-Length", str(len(content))),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
                (
                    "Content-Security-Policy",
                    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src data: blob:; frame-ancestors 'none'",
                ),
            ],
        )
        return [content]

    path, method = env["PATH_INFO"], env["REQUEST_METHOD"]
    if path == "/health" and method == "GET":
        return reply("200 OK", dict(service="Plantrace", model=VERSION, ready=True))
    if path == "/" and method == "GET":
        return reply(
            "200 OK", (Path(__file__).parent / "frontend/prototype/index.html").read_bytes()
        )
    if path != "/v1/plans":
        return reply("404 Not Found", dict(error="Нет такого пути"))
    if method != "POST":
        return reply("405 Method Not Allowed", dict(error="Ожидается POST"))
    if env.get("CONTENT_TYPE", "").split(";")[0] not in ("image/png", "image/jpeg", "image/webp"):
        return reply("415 Unsupported Media Type", dict(error="Выберите PNG, JPEG или WebP"))
    try:
        size = int(env.get("CONTENT_LENGTH") or "0")
    except ValueError:
        size = 0
    if size <= 0:
        return reply("400 Bad Request", dict(error="Нужен непустой файл с Content-Length"))
    if size > LIMIT:
        return reply("413 Content Too Large", dict(error="Файл больше 8 МиБ"))
    try:
        raw = env["wsgi.input"].read(size)
    except TimeoutError:
        return reply("408 Request Timeout", dict(error="Загрузка прервалась. Повторите отправку"))
    if len(raw) != size:
        return reply("400 Bad Request", dict(error="Файл получен не полностью"))
    run_id = uuid.uuid4().hex
    started = time.perf_counter()
    try:
        report, files = analyze(raw)
    except InputError as exc:
        trace(run_id, "engine.analyze", started, "invalid_input")
        return reply("422 Unprocessable Entity", dict(error=str(exc)))
    except Exception:
        trace(run_id, "engine.analyze", started, "failure")
        return reply("503 Service Unavailable", dict(error="Обработка снимка временно недоступна"))
    trace(run_id, "engine.analyze", started, report["status"])
    started = time.perf_counter()
    try:
        if url := os.getenv("JOURNAL_URL"):
            safe = {k: report[k] for k in ("model", "status", "elapsed_ms", "stability", "reasons")}
            data = json.dumps(dict(id=run_id, report=safe)).encode()
            req = urllib.request.Request(url, data, {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=4) as res:
                if res.status != 201:
                    raise OSError("journal failure")
        else:
            record(os.getenv("PLANTRACE_DB", "plantrace.sqlite3"), run_id, report)
    except (sqlite3.Error, OSError):
        trace(run_id, "journal.record", started, "failure")
        return reply("503 Service Unavailable", dict(error="Журнал временно недоступен"))
    trace(run_id, "journal.record", started, "stored")
    assets = {name: base64.b64encode(raw).decode() for name, raw in files.items()}
    return reply("200 OK", dict(id=run_id, report=report, files=assets))


if __name__ == "__main__":
    with make_server(os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "8000")),
                     app, handler_class=LocalRequestHandler) as http:
        http.serve_forever()
