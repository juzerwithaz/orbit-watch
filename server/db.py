"""The jobs table: every "process this lake" request, and how far it has got.

A job's life:  queued -> running -> done
                                 -> failed   (error holds a plain message)
The API adds jobs; the worker claims them one at a time and updates them.

SQLite = a whole database in one file, built into Python. The API and the worker are two
separate programs; both open the same file, and SQLite makes sure their writes don't clash.
"""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,            -- lake id, e.g. bellandur
    bbox        TEXT,                     -- JSON [west, south, east, north], or NULL = known lake
    before      TEXT NOT NULL,            -- JSON list of years, e.g. ["2019", "2020"]
    after       TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'queued',
    stage       TEXT,                     -- what the worker is doing right now
    error       TEXT,
    created_at  TEXT NOT NULL,
    started_at  TEXT,
    finished_at TEXT
)
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: the web server may use the connection from different threads.
    conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)  # autocommit
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["status"]
    # WAL mode: readers (the API) don't block the writer (the worker) and vice versa.
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(SCHEMA)
    return conn


def as_dict(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    job = dict(row)
    for key in ("bbox", "before", "after"):
        job[key] = json.loads(job[key]) if job[key] is not None else None
    return job


def create_job(conn, name: str, bbox, before: list[str], after: list[str]) -> dict:
    cur = conn.execute(
        "INSERT INTO jobs (name, bbox, before, after, created_at) VALUES (?, ?, ?, ?, ?)",
        (name, json.dumps(bbox) if bbox is not None else None, json.dumps(before),
         json.dumps(after), now()))
    return get_job(conn, cur.lastrowid)


def get_job(conn, job_id: int) -> dict | None:
    return as_dict(conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone())


def find_job(conn, name: str, before: list[str], after: list[str],
             statuses=("queued", "running", "done")) -> dict | None:
    """The latest job for the same lake and periods that hasn't failed: a repeat request can
    reuse it instead of starting a second 40-minute job."""
    marks = ",".join("?" * len(statuses))
    row = conn.execute(
        f"SELECT * FROM jobs WHERE name = ? AND before = ? AND after = ? AND status IN ({marks})"
        " ORDER BY id DESC LIMIT 1",
        (name, json.dumps(before), json.dumps(after), *statuses)).fetchone()
    return as_dict(row)


def claim_next(conn) -> dict | None:
    """Take the oldest queued job and mark it running, in ONE statement, so two workers
    could never grab the same job."""
    row = conn.execute(
        "UPDATE jobs SET status = 'running', started_at = ?, stage = 'starting' "
        "WHERE id = (SELECT id FROM jobs WHERE status = 'queued' ORDER BY id LIMIT 1) "
        "RETURNING *", (now(),)).fetchone()
    return as_dict(row)


def set_stage(conn, job_id: int, stage: str) -> None:
    conn.execute("UPDATE jobs SET stage = ? WHERE id = ?", (stage, job_id))


def finish(conn, job_id: int, error: str | None = None) -> None:
    conn.execute("UPDATE jobs SET status = ?, error = ?, stage = NULL, finished_at = ? "
                 "WHERE id = ?", ("failed" if error else "done", error, now(), job_id))


def requeue_interrupted(conn) -> int:
    """Jobs left 'running' when the worker was stopped go back in the queue. Safe to redo:
    months already downloaded are skipped."""
    return conn.execute("UPDATE jobs SET status = 'queued', stage = NULL "
                        "WHERE status = 'running'").rowcount
