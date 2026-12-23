"""Local WSGI entry point. Bind to loopback outside containers."""

import json
import os
from wsgiref.simple_server import make_server
from plantrace.engine import VERSION


def app(env, start):
    ok = env["PATH_INFO"] in ("/", "/health") and env["REQUEST_METHOD"] == "GET"
    payload = json.dumps(dict(service="Plantrace", model=VERSION, ready=ok)).encode()
    start("200 OK" if ok else "404 Not Found", [("Content-Type", "application/json")])
    return [payload]


if __name__ == "__main__":
    with make_server(
        os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "8000")), app
    ) as http:
        http.serve_forever()
