"""The worker: a separate program that does the slow work the API hands out.

Forever: take the oldest queued job, run process_lake() on it, mark it done or failed.
If nothing is queued, wait a few seconds and look again ("polling"). One job at a time:
each job already keeps the network and disk busy, and jobs are rare.

Run (in its own terminal, next to the API):  uv run python -m server.worker
Stop with Ctrl+C. A job stopped half-way is put back in the queue when the worker restarts,
and redoing it is cheap because months already downloaded are skipped.
"""

import time
import traceback

from pipeline.config import ROOT, load_settings
from pipeline.process_lake import process_lake
from server import db


def run_once(conn, settings: dict, process=process_lake) -> dict | None:
    """Claim and run one job. Returns the job, or None if the queue was empty.
    process is a parameter so tests can pass a fast fake instead of a 40-minute download."""
    job = db.claim_next(conn)
    if job is None:
        return None
    print(f"job {job['id']}: {job['name']} {job['before']} vs {job['after']}")
    try:
        process(settings, job["name"], job["bbox"], job["before"], job["after"],
                progress=lambda stage: (db.set_stage(conn, job["id"], stage),
                                        print(f"  {stage}")))
        db.finish(conn, job["id"])
        print(f"job {job['id']}: done")
    except Exception as e:  # any failure ends THIS job, never the worker
        traceback.print_exc()
        message = str(e) if isinstance(e, ValueError) else f"{type(e).__name__}: {e}"
        db.finish(conn, job["id"], error=message)
        print(f"job {job['id']}: failed ({message})")
    return db.get_job(conn, job["id"])


def main() -> None:
    settings = load_settings()
    conn = db.connect(ROOT / settings["server"]["db_path"])
    if n := db.requeue_interrupted(conn):
        print(f"Put {n} interrupted job(s) back in the queue")
    print("Worker waiting for jobs (Ctrl+C to stop)")
    while True:
        if run_once(conn, settings) is None:
            time.sleep(settings["server"]["poll_seconds"])


if __name__ == "__main__":
    main()
