import io
import json
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from baseline import regressions, summarize
from examples import photo
from tests.test_design import request


class Baseline(unittest.TestCase):
    def test_dev_report_and_gate(self):
        report = json.loads(Path("docs/experiments/baseline-dev.json").read_text())
        cases = json.loads(Path("docs/quality/golden-dataset/cases.json").read_text())
        self.assertEqual({s["id"] for s in report["samples"]},
                         {r["id"] for r in cases if r["split"] == "dev"})
        summary = summarize(report["samples"])
        self.assertEqual(summary, report["summary"])
        self.assertFalse(regressions(summary))
        for key, value in {"mean_iou": .76, "iou_at_085": 4, "status_matches": 9,
                           "valid_retakes": 0, "unsafe_ok": 1, "n": 10}.items():
            with self.subTest(metric=key):
                self.assertTrue(regressions(dict(summary, **{key: value})))

    def test_model_failure_trace(self):
        logs = io.StringIO()
        with patch("service.analyze", side_effect=RuntimeError("internal")), redirect_stderr(logs):
            status, raw = request(photo("PT-002"), "image/webp")
        self.assertEqual(status, 503)
        self.assertNotIn(b"internal", raw)
        span = json.loads(logs.getvalue())
        self.assertEqual(span["span"], "engine.analyze")
        self.assertEqual(span["outcome"], "failure")
        self.assertEqual(span["tokens"], 0)
        self.assertNotIn("PT-002", logs.getvalue())
