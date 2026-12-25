import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

from examples import photo
from tests.evals.load import p95
from tests.test_design import request


class Release(unittest.TestCase):
    def test_nearest_rank(self):
        self.assertEqual(p95([{"ms": n} for n in range(30, 0, -1)]), 29)

    def test_unavailable_sqlite_and_recovery(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stderr(io.StringIO()):
            with patch.dict(os.environ, JOURNAL_URL="", PLANTRACE_DB=folder):
                status, body = request(photo("PT-015"), "image/webp")
                self.assertEqual(status, 503)
                self.assertEqual(set(json.loads(body)), {"error"})
            with patch.dict(os.environ, JOURNAL_URL="", PLANTRACE_DB=folder + "/runs.sqlite3"):
                status, body = request(photo("PT-015"), "image/webp")
                self.assertEqual(status, 200)
                self.assertIn("plan.svg", json.loads(body)["files"])
