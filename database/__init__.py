"""Store diagnostics without pixels, original names or floor geometry."""

import sqlite3
from contextlib import closing
from pathlib import Path


def record(path, run_id, report):
    with closing(sqlite3.connect(path, timeout=3)) as db:
        db.executescript(Path(__file__).with_name("schema.sql").read_text())
        with db:
            db.execute(
                "INSERT INTO run(id,model,status,elapsed_ms,stability) VALUES(?,?,?,?,?)",
                (
                    run_id,
                    report["model"],
                    report["status"],
                    report["elapsed_ms"],
                    report["stability"],
                ),
            )
            db.executemany(
                "INSERT INTO reason VALUES(?,?,?)",
                [(run_id, n, reason) for n, reason in enumerate(report["reasons"])],
            )
            db.execute("DELETE FROM run WHERE created_utc < datetime('now','-7 days')")
