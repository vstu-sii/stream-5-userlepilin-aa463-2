import base64
import io
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evals import validate
from examples import photo
from plantrace.engine import analyze, read_image
from plantrace.vision import layers, resize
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
    def test_interrupted_upload_has_no_inference(self):
        with patch("service.analyze") as analyze:
            self.assertEqual(request(b"partial", length=20)[0], 400)
            with patch("io.BytesIO") as stream:
                stream.return_value.read.side_effect = TimeoutError
                code, body = request(b"upload")
            self.assertEqual(code, 408)
            self.assertEqual(set(json.loads(body)), {"error"})
            analyze.assert_not_called()

    def test_api_roundtrip(self):
        with (
            tempfile.TemporaryDirectory() as t,
            patch.dict(os.environ, PLANTRACE_DB=t + "/runs.db"),
        ):
            status, raw = request(photo("PT-002"), "image/webp")
            self.assertEqual(status, 200)
            result = json.loads(raw)
            self.assertIn(b"<svg", base64.b64decode(result["files"]["plan.svg"]))
            self.assertIn(result["report"]["status"], ("ok", "review"))
            self.assertFalse(result["report"]["fallback"])
            report = json.loads(request(photo("PT-014"), "image/webp")[1])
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
        raw = photo("PT-039")
        mask, axes, info = layers(resize(read_image(raw)))
        self.assertGreater(info["diagonal_pixels"], 0)
        self.assertTrue((mask & ~axes).any())
        j, _ = analyze(raw)
        self.assertEqual(j["status"], "review")
        self.assertTrue(j["recovered"])
        self.assertTrue(j["contour"])

    def test_photo_with_table(self):
        raw = photo("PT-017")
        j, _ = analyze(raw)
        self.assertTrue(j["contour"])
        self.assertEqual(j["status"], "review")
        self.assertIn("table", j)

    def test_leakage(self):
        a = dict(
            id="a",
            split="dev",
            apartment="a",
            series="x",
            source="u",
            sha256="s",
            approved=True,
            synthetic=False,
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
            synthetic=False,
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
                self.assertEqual(request(photo("PT-002"), "image/webp")[0], 200)
            with patch("service.urllib.request.urlopen", side_effect=OSError()):
                self.assertEqual(request(photo("PT-002"), "image/webp")[0], 503)
