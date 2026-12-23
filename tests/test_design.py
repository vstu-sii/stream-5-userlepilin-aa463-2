import base64
import io
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

from evals import validate
from examples import plan
from plantrace.engine import analyze, encode
from plantrace.geometry import reconstruct
from plantrace.vision import orthogonal
from service import app


def request(data=b"", mime="image/png", path="/v1/plans", method="POST", length=None):
    state = []
    env = dict(
        PATH_INFO=path,
        REQUEST_METHOD=method,
        CONTENT_TYPE=mime,
        CONTENT_LENGTH=str(len(data) if length is None else length),
    )
    env["wsgi.input"] = io.BytesIO(data)
    body = b"".join(app(env, lambda status, headers: state.append(status)))
    return int(state[0][:3]), body


class Design(unittest.TestCase):
    def test_api_roundtrip(self):
        with (
            tempfile.TemporaryDirectory() as t,
            patch.dict(os.environ, PLANTRACE_DB=t + "/runs.db"),
        ):
            status, raw = request(encode(plan()))
            self.assertEqual(status, 200)
            result = json.loads(raw)
            self.assertIn(b"<svg", base64.b64decode(result["files"]["plan.svg"]))
            self.assertEqual(result["report"]["status"], "ok")
            report = json.loads(request(encode(Image.new("L", (480, 480), 255)))[1])
            self.assertEqual(report["report"]["status"], "retake")
            self.assertNotIn("plan.svg", report["files"])
            db = sqlite3.connect(t + "/runs.db")
            try:
                self.assertEqual(db.execute("SELECT count(*) FROM run").fetchone()[0], 2)
                self.assertEqual(
                    db.execute(
                        "SELECT description FROM reason WHERE run_id=?", (result["id"],)
                    ).fetchone()[0],
                    result["report"]["reasons"][0],
                )
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            finally:
                db.close()

    def test_contract(self):
        self.assertIn(b"/v1/plans", request(path="/", method="GET")[1])
        self.assertTrue(json.loads(request(path="/health", method="GET")[1])["ready"])
        for args, code in [
            (dict(), 400),
            (dict(length=9000000), 413),
            (dict(mime="text/html"), 415),
            (dict(data=b"broken"), 422),
            (dict(method="GET"), 405),
            (dict(path="/../foo"), 404),
        ]:
            self.assertEqual(request(**args)[0], code)
        spec = json.loads(Path("api/openapi.yaml").read_text())
        self.assertEqual(
            set(spec["paths"]["/v1/plans"]["post"]["responses"]),
            {"200", "400", "413", "415", "422", "503"},
        )

    def test_diagonals(self):
        im = Image.new("L", (768, 576), 245)
        p = ImageDraw.Draw(im)
        p.rectangle((90, 44, 670, 530), outline=30, width=4)
        p.line((320, 44, 320, 220, 404, 304, 495, 213, 495, 44), 20, 4)
        p.line((404, 304, 404, 530), 20, 4)
        self.assertEqual(reconstruct(orthogonal(im)[0])[1]["cells"], 1)
        j, _ = analyze(encode(im))
        self.assertEqual(j["cells"], 3)
        self.assertEqual(j["status"], "review")

    def test_table_below_plan(self):
        im = Image.new("L", (600, 768), 248)
        im.paste(plan().resize((570, 375)), (15, 0))
        p = ImageDraw.Draw(im)
        for y in range(430, 731, 42):
            p.line((100, y, 510, y), 25, 3)
        for x in (100, 188, 410, 510):
            p.line((x, 430, x, 724), 25, 3)
        j, _ = analyze(encode(im))
        self.assertTrue(j["table"])
        self.assertTrue(j["contour"])
        self.assertLess(max(v[1] for v in j["contour"]), 400)
        self.assertEqual(j["status"], "review")

    def test_leakage(self):
        a = dict(
            id="a",
            split="dev",
            apartment="a",
            series="x",
            source="u",
            sha256="s",
            approved=True,
            expected="retake",
        )
        b = dict(
            id="b",
            split="blind",
            apartment="b",
            series="y",
            source="v",
            sha256="t",
            approved=True,
            expected="retake",
        )
        validate([a, b])
        for k in ("apartment", "source", "series", "sha256", "id"):
            with self.assertRaises(ValueError):
                validate([a, {**b, k: a[k]}])
        with self.assertRaises(ValueError):
            validate([{**a, "approved": False}])

    def test_journal_boundary(self):
        from database.__main__ import app as journal

        def forward(req, timeout):
            data = json.loads(req.data)
            self.assertEqual(
                set(data["report"]), {"status", "model", "reasons", "elapsed_ms", "stability"}
            )
            statuses = []
            journal(
                dict(
                    PATH_INFO="/runs",
                    REQUEST_METHOD="POST",
                    CONTENT_LENGTH=str(len(req.data)),
                    **{"wsgi.input": io.BytesIO(req.data)},
                ),
                lambda s, h: statuses.append(s),
            )
            self.assertEqual(statuses, ["201 Created"])
            result = io.BytesIO()
            result.status = 201
            return result

        with (
            tempfile.TemporaryDirectory() as t,
            patch.dict(
                os.environ, JOURNAL_URL="http://journal:8001/runs", PLANTRACE_DB=t + "/runs.db"
            ),
        ):
            with patch("service.urllib.request.urlopen", forward):
                self.assertEqual(request(encode(plan()))[0], 200)
            with patch("service.urllib.request.urlopen", side_effect=OSError()):
                self.assertEqual(request(encode(plan()))[0], 503)
