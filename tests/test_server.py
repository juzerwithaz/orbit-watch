import json

import pytest
from fastapi.testclient import TestClient

from pipeline.config import load_settings
from server import db
from server.api import create_app
from server.worker import run_once

BOX = [77.64, 12.91, 77.69, 12.95]


@pytest.fixture
def settings(tmp_path):
    """Real settings, but the database and result folders live in a temporary folder."""
    s = load_settings()
    s["server"]["db_path"] = str(tmp_path / "test.db")
    s["change"]["out_dir"] = str(tmp_path / "change")
    s["area"]["requested_dir"] = str(tmp_path / "lakes")
    return s


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings))


# ---- the jobs table

def test_job_life(settings):
    conn = db.connect(settings["server"]["db_path"])
    job = db.create_job(conn, "lake", BOX, ["2019"], ["2023"])
    assert job["status"] == "queued" and job["bbox"] == BOX
    assert db.claim_next(conn)["status"] == "running"
    assert db.claim_next(conn) is None          # nothing else queued
    assert db.requeue_interrupted(conn) == 1    # worker stopped: back in the queue
    db.claim_next(conn)
    db.finish(conn, job["id"])
    assert db.get_job(conn, job["id"])["status"] == "done"
    assert db.find_job(conn, "lake", ["2019"], ["2023"])["id"] == job["id"]
    assert db.find_job(conn, "lake", ["2018"], ["2023"]) is None


# ---- the API

def test_post_job_then_repeat_reuses_it(client):
    r = client.post("/jobs", json={"name": "newlake", "bbox": BOX})
    assert r.status_code == 202 and r.json()["status"] == "queued"
    again = client.post("/jobs", json={"name": "newlake", "bbox": BOX})
    assert again.status_code == 200 and again.json()["id"] == r.json()["id"]
    assert client.get(f"/jobs/{r.json()['id']}").json()["name"] == "newlake"


@pytest.mark.parametrize("body, code, message", [
    ({"name": "Bad Name", "bbox": BOX}, 422, "name"),
    ({"name": "newlake"}, 422, "send a bbox"),
    ({"name": "newlake", "bbox": [77.0, 12.0, 78.0, 13.0]}, 422, "limit"),
    ({"name": "puzhal", "bbox": BOX}, 409, "already used"),
])
def test_bad_jobs_are_refused(client, body, code, message):
    r = client.post("/jobs", json=body)
    assert r.status_code == code and message in r.json()["detail"]


def test_known_lake_needs_no_box(client):
    assert client.post("/jobs", json={"name": "puzhal"}).status_code == 202


def test_lakes_list_and_missing(client, settings, tmp_path):
    folder = tmp_path / "change" / "testlake"
    folder.mkdir(parents=True)
    (folder / "summary.json").write_text(json.dumps(
        {"lake": "testlake", "before": ["2019"], "after": ["2023"], "hectares": {"lost water": 1.5}}))
    assert client.get("/lakes").json()[0]["hectares"]["lost water"] == 1.5
    assert client.get("/lakes/nolake").status_code == 404
    assert client.get("/jobs/999").status_code == 404


# ---- the worker

def test_worker_runs_a_job_and_reports_stages(settings):
    conn = db.connect(settings["server"]["db_path"])
    job = db.create_job(conn, "lake", BOX, ["2019"], ["2023"])
    stages = []

    def fake_process(settings, name, bbox, before, after, progress):
        progress("monthly images 2019")
        stages.append(db.get_job(conn, job["id"])["stage"])  # visible while running

    assert run_once(conn, settings, fake_process)["status"] == "done"
    assert stages == ["monthly images 2019"]
    assert run_once(conn, settings, fake_process) is None  # queue empty


def test_worker_marks_failure_and_keeps_going(settings):
    conn = db.connect(settings["server"]["db_path"])
    db.create_job(conn, "lake", BOX, ["2019"], ["2023"])

    def broken(*args, **kwargs):
        raise ConnectionError("network down")

    job = run_once(conn, settings, broken)
    assert job["status"] == "failed" and "network down" in job["error"]


def test_overlay_is_placed_and_coloured(tmp_path):
    import numpy as np
    import rasterio
    from PIL import Image
    from rasterio.transform import from_origin

    from server.overlay import overlay_for

    codes = np.full((100, 100), 4, np.uint8)  # no lasting change: transparent
    codes[10:20, 10:20] = 1                   # lost water: red
    with rasterio.open(tmp_path / "change.tif", "w", driver="GTiff", height=100, width=100,
                       count=1, dtype="uint8", crs="EPSG:32644",
                       transform=from_origin(400000, 1450000, 10, 10)) as dst:
        dst.write(codes, 1)
    corners = overlay_for(tmp_path)
    (west, north), _, (east, south), _ = corners
    # UTM 44N, x 400-401 km, y 1449-1450 km: around 80.07 E, 13.1 N, about 1 km across
    assert 80.0 < west < east < 80.2 and 13.0 < south < north < 13.2
    assert 0.008 < east - west < 0.011
    rgba = np.array(Image.open(tmp_path / "overlay.png"))
    assert rgba[..., 3].max() == 255 and (rgba[..., 3] == 0).mean() > 0.9  # mostly see-through
    red = rgba[rgba[..., 3] == 255][:, :3]
    assert (red == [214, 69, 61]).all()  # #d6453d, the "lost water" colour
