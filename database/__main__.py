"""Private diagnostics service on the Compose network. No upload endpoint."""

import json
import os
import re
import sqlite3
from wsgiref.simple_server import make_server

from . import record


def app(env, start):
    def send(status):
        start(status, [("Content-Length", "0")])
        return [b""]

    if env["PATH_INFO"] == "/health" and env["REQUEST_METHOD"] == "GET":
        return send("200 OK")
    if env["PATH_INFO"] != "/runs" or env["REQUEST_METHOD"] != "POST":
        return send("404 Not Found")
    try:
        n = int(env.get("CONTENT_LENGTH") or 0)
        if not 0 < n <= 8192:
            return send("400 Bad Request")
        body = json.loads(env["wsgi.input"].read(n))
        if not re.fullmatch("[a-f0-9]{32}", body["id"]):
            return send("400 Bad Request")
        report = body["report"]
        if not (
            isinstance(report["reasons"], list)
            and 1 <= len(report["reasons"]) <= 10
            and all(isinstance(s, str) and len(s) <= 300 for s in report["reasons"])
            and re.fullmatch("[a-z0-9][a-z0-9.-]{0,59}", report["model"])
            and report["status"] in ("ok", "review", "retake")
            and 0 <= report["stability"] <= 1
            and 0 <= report["elapsed_ms"] < 1e8
        ):
            return send("400 Bad Request")
        record(os.environ["PLANTRACE_DB"], body["id"], report)
    except (KeyError, ValueError, TypeError, RecursionError):
        return send("400 Bad Request")
    except sqlite3.Error:
        return send("503 Service Unavailable")
    return send("201 Created")


if __name__ == "__main__":
    with make_server("0.0.0.0", 8001, app) as http:
        http.serve_forever()
