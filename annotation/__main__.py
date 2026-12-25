"""Run with python -m annotation from the lab 2 repository."""

import argparse
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from .store import ROOT, Store


def handler(store):
    lock = Lock()

    class LocalReview(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, obj, content_type="application/json", status=200):
            data = obj if isinstance(obj, bytes) else json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            )
            self.end_headers()
            self.wfile.write(data)

        def allowed(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if not self.allowed():
                return self.respond({}, status=403)
            if self.path == "/rows":
                return self.respond({"rows": store.rows(), "fixed": store.fixed})
            if self.path in ["/", "/review.css", "/review.js"]:
                file = Path(__file__).with_name(self.path[1:] or "index.html")
            elif self.path.startswith("/photo/") and self.path[7:] in store.files:
                file = store.files[self.path[7:]]
            else:
                return self.respond({}, status=404)
            return self.respond(file.read_bytes(), mimetypes.guess_type(file.name)[0])

        def do_POST(self):
            if (
                not self.allowed()
                or self.path != "/save"
                or self.headers.get("Origin") != "http://" + self.headers["Host"]
                or self.headers.get_content_type() != "application/json"
            ):
                return self.respond({}, status=403)
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 0 < n <= 100000:
                    raise ValueError("Недопустимый размер записи")
                body = json.loads(self.rfile.read(n))
                with lock:
                    result = store.save(body)
                self.respond(result)
            except (TypeError, KeyError, ValueError, IndexError) as e:
                self.respond({"error": str(e)}, status=400)

    return LocalReview


def main():
    parser = argparse.ArgumentParser(description="Сверка разметки без прогноза модели")
    parser.add_argument("mode", choices=["serve", "check", "export"], default="serve", nargs="?")
    parser.add_argument("--port", type=int, default=8875)
    args = parser.parse_args()
    store = Store(ROOT.parent.parent / "dataset", ROOT.parent / "private/review")
    if len(store.rows()) != 50:
        parser.error("Ожидались PT-001 … PT-050")
    rows = store.rows()
    print(f"Оригиналы {len(rows)}, сверено человеком {sum(x['approved'] for x in rows)}")
    if args.mode == "check":
        for split in ("train", "dev", "reserve", "blind"):
            group = [r for r in rows if r["split"] == split]
            print(split, len(group), "подтверждено", sum(x["approved"] for x in group))
        return
    if args.mode == "export":
        try:
            print(store.export())
        except ValueError as e:
            parser.error(str(e))
        return
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler(store)) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
