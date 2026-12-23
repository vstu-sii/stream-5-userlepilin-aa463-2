PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS run (
  id TEXT PRIMARY KEY NOT NULL,
  created_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  model TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('ok','review','retake')),
  elapsed_ms REAL NOT NULL CHECK(elapsed_ms >= 0),
  stability REAL NOT NULL CHECK(stability BETWEEN 0 AND 1)
);
CREATE TABLE IF NOT EXISTS reason (
  run_id TEXT NOT NULL REFERENCES run(id) ON DELETE CASCADE,
  position INTEGER NOT NULL,
  description TEXT NOT NULL,
  PRIMARY KEY(run_id,position)
);
