import io
import json
import os
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from ab import decision
from examples import photo
from monitoring.dashboard import summarize
from tests.test_design import request


class Infrastructure(unittest.TestCase):
    def test_experiment_selection_and_coverage(self):
        report = json.loads(Path("docs/experiments/ab-dev.json").read_text())
        manifest = json.loads(Path("docs/quality/golden-dataset/cases.json").read_text())
        ids = sorted(r["id"] for r in manifest if r["split"] == "dev")
        for variant in ("A", "B"):
            for repeat in (1, 2):
                self.assertEqual(ids, sorted(r["id"] for r in report["samples"]
                                            if r["variant"] == variant and r["repeat"] == repeat))
        a, b = report["summary"]["A"], report["summary"]["B"]
        checks = decision(a, b)
        self.assertEqual(checks, report["criteria"])
        self.assertEqual(report["choice"], "B" if all(checks.values()) else "A")
        self.assertTrue(all(decision(a, dict(a, cpu_ms=a["cpu_ms"] * .8)).values()))

    def test_trace_alerts(self):
        engine = dict(trace_id="a"*32, span="engine.analyze", outcome="review",
                      duration_ms=350, tokens=0, llm_calls=0)
        db = dict(engine, span="journal.record", outcome="stored", duration_ms=5)
        def inspect(*events):
            return summarize(["unstructured log", *map(json.dumps, events)])[1:]
        self.assertEqual(inspect(engine, db), (355, 0))
        for change in (dict(tokens=1), dict(llm_calls=1), dict(duration_ms=2001)):
            self.assertEqual(inspect(dict(engine, **change), db)[1], 1)
        self.assertEqual(inspect(engine)[1], 1)
        self.assertEqual(inspect(engine, dict(db, outcome="failure"))[1], 1)

    def test_unavailable_journal_does_not_confirm_export(self):
        logs = io.StringIO()
        with (patch.dict(os.environ, JOURNAL_URL="http://journal:8001/runs"),
              patch("service.urllib.request.urlopen", side_effect=TimeoutError) as send,
              redirect_stderr(logs)):
            code, raw = request(photo("PT-015"), "image/webp")
        self.assertEqual(code, 503)
        self.assertEqual(set(json.loads(raw)), {"error"})
        self.assertEqual(send.call_args.kwargs["timeout"], 4)
        sent = json.loads(send.call_args.args[0].data)
        self.assertEqual(set(sent["report"]), {"model", "status", "elapsed_ms", "stability", "reasons"})
        spans = [json.loads(s) for s in logs.getvalue().splitlines()]
        self.assertEqual([s["trace_id"] for s in spans], [sent["id"]]*2)
        self.assertEqual(spans[-1]["outcome"], "failure")

    def test_dashboard_separates_http_logs_and_traces(self):
        from monitoring.dashboard import render
        span = dict(trace_id="b"*32, span="engine.analyze", outcome="review",
                    duration_ms=70, tokens=0, llm_calls=0)
        spans = [json.dumps(span), json.dumps(dict(span, span="journal.record", outcome="stored"))]
        prefix = '192.0.2.1 - - [25/Dec/2026 10:28:01] '
        logs = [prefix + '"GET /health HTTP/1.1" 200 66',
                prefix + '"POST /v1/plans HTTP/1.1" 200 533',
                prefix + '"POST /v1/plans HTTP/1.1" 415 45']
        html, alerts = render(iter(logs + spans))
        self.assertEqual(alerts, 0)
        self.assertIn("Загрузок — 2 · 2xx — 1 · 4xx — 1", html)
        self.assertIn("Проверки готовности с 200 — 1 из 1", html)
        self.assertIn("Запросов со спанами — 1", html)
        self.assertIn("25/Dec/2026 10:28:01", html)
        self.assertNotIn("192.0.2.1", html)
        self.assertEqual(render(spans)[1], 1)
        self.assertEqual(render(spans + [prefix + '"GET /health HTTP/1.1" 503 77'])[1], 1)
