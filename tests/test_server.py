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
    s["server"]["examples_dir"] = ""  # start empty; examples are tested on their own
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
    rgba = np.array(Image.open(tmp_path / "overlay_change.png"))
    assert rgba[..., 3].max() == 255 and (rgba[..., 3] == 0).mean() > 0.9  # mostly see-through
    red = rgba[rgba[..., 3] == 255][:, :3]
    assert (red == [214, 69, 61]).all()  # #d6453d, the "lost water" colour


def write_lake(folder):
    """A tiny fake result: 100 x 100 px near Chennai, a pond in the top-left corner."""
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    folder.mkdir(parents=True)
    profile = dict(driver="GTiff", height=100, width=100, count=1, crs="EPSG:32644",
                   transform=from_origin(400000, 1450000, 10, 10))
    before = np.zeros((100, 100), np.float32)
    after = before.copy()
    after[:20, :20] = 0.5
    before[50, 50] = np.nan
    change = np.full((100, 100), 4, np.uint8)
    change[:20, :20] = 5  # wetter
    for name, data in (("frequency_before.tif", before), ("frequency_after.tif", after),
                       ("change.tif", change)):
        with rasterio.open(folder / name, "w", dtype=data.dtype, **profile) as dst:
            dst.write(data, 1)
    (folder / "summary.json").write_text(json.dumps(
        {"lake": folder.name, "before": ["2019"], "after": ["2023"], "hectares": {}}))


def test_lake_comes_with_its_story(client, tmp_path):
    folder = tmp_path / "change" / "storylake"
    write_lake(folder)  # its summary has no monthly list: made before that existed
    assert client.get("/lakes/storylake").json()["story"] == []
    monthly = [{"month": f"{y}-{m:02d}", "water_ha": 100.0, "seen": 1.0}
               for y in (2019, 2023) for m in range(1, 13)]
    monthly[5]["water_ha"] = 5.0  # June 2019
    monthly[0]["seen"] = 0.5      # January 2019 mostly hidden by cloud
    (folder / "summary.json").write_text(json.dumps(
        {"lake": "storylake", "before": ["2019"], "after": ["2023"], "hectares": {},
         "monthly": monthly}))
    lake = client.get("/lakes/storylake").json()
    assert "Lowest water seen: June 2019, 5.0 ha (5% of full size)." in lake["story"]
    assert [r["source"] for r in lake["timeline"][:2]] == [None, "photo"]
    assert not lake["timeline"][1]["frame"]  # no picture drawn for that month
    assert lake["figures"] == {"full_ha": 100.0, "before_ha": 100.0, "after_ha": 100.0}
    assert client.get("/lakes").json()[0]["cover"] is None
    (folder / "frames").mkdir()
    for month in ("2019-01", "2019-03"):  # January's photo is cloudy: not a good cover
        (folder / "frames" / f"{month}.webp").write_bytes(b"picture")
    assert client.get("/lakes").json()[0]["cover"] == "2019-03"


def test_monthly_pictures(client, tmp_path):
    folder = tmp_path / "change" / "pond"
    write_lake(folder)
    (folder / "frames").mkdir()
    (folder / "frames" / "2019-02.webp").write_bytes(b"picture")
    r = client.get("/lakes/pond/frames/2019-02.webp")
    assert r.status_code == 200 and r.content == b"picture"
    assert r.headers["content-type"] == "image/webp"
    assert client.get("/lakes/pond/frames/2019-03.webp").status_code == 404
    assert client.get("/lakes/pond/frames/..%2Fsummary.webp").status_code == 404


def test_wikipedia_background_none_and_failure(client, tmp_path, monkeypatch):
    from server import wikipedia
    write_lake(tmp_path / "change" / "pond")
    (tmp_path / "lakes").mkdir()
    ring = [[80.0, 13.1], [80.1, 13.1], [80.1, 13.2], [80.0, 13.2], [80.0, 13.1]]
    (tmp_path / "lakes" / "pond.geojson").write_text(json.dumps({"type": "FeatureCollection",
        "features": [{"type": "Feature", "properties": {},
                      "geometry": {"type": "Polygon", "coordinates": [ring]}}]}))
    article = {"index": 1, "title": "Pond Lake", "extract": "Pond Lake is a lake.",
               "fullurl": "https://en.wikipedia.org/wiki/Pond_Lake",
               "coordinates": [{"lon": 80.05, "lat": 13.15}]}
    wikipedia.background.cache_clear()
    monkeypatch.setattr(wikipedia, "_fetch", lambda url, ua: {"query": {"pages": [article]}})
    assert client.get("/lakes/pond/wikipedia").json()["title"] == "Pond Lake"

    wikipedia.background.cache_clear()
    monkeypatch.setattr(wikipedia, "_fetch", lambda url, ua: {})  # no search results
    r = client.get("/lakes/pond/wikipedia")
    assert r.status_code == 200 and r.json() is None

    def down(url, ua):
        raise wikipedia.WikipediaError("Wikipedia is unavailable right now (timed out)")
    wikipedia.background.cache_clear()
    monkeypatch.setattr(wikipedia, "_fetch", down)
    assert client.get("/lakes/pond/wikipedia").status_code == 502


def test_point_values_and_frequency_layer(client, tmp_path):
    import numpy as np
    from PIL import Image

    write_lake(tmp_path / "change" / "pond")
    # x 400000-400200, y 1449800-1450000 is the pond; its centre in lon/lat:
    from rasterio.warp import transform
    (lon,), (lat,) = transform("EPSG:32644", "EPSG:4326", [400100], [1449900])
    r = client.get("/lakes/pond/at", params={"lon": lon, "lat": lat})
    assert r.json() == {"water_before": 0.0, "water_after": 0.5, "change": "wetter"}
    assert client.get("/lakes/pond/at", params={"lon": 0, "lat": 0}).status_code == 404

    assert client.get("/lakes/pond/overlay/water_after.png").status_code == 200
    rgba = np.array(Image.open(tmp_path / "change" / "pond" / "overlay_water_after.png"))
    shown = rgba[..., 3] == 255
    assert 0.02 < shown.mean() < 0.06  # the pond (4 % of the area) and nothing else
    assert client.get("/lakes/pond/overlay/nonsense.png").status_code == 404


def test_water_layer_hides_roofs(tmp_path):
    import numpy as np
    import rasterio
    from PIL import Image
    from rasterio.transform import from_origin

    from server.overlay import overlay_for

    write_lake(tmp_path / "pond")
    wc = np.full((100, 100), 10, np.uint8)  # tree cover
    wc[:20, :10] = 50                       # half the pond is "built-up" (a roof)
    with rasterio.open(tmp_path / "wc.tif", "w", driver="GTiff", height=100, width=100, count=1,
                       dtype="uint8", crs="EPSG:32644",
                       transform=from_origin(400000, 1450000, 10, 10)) as dst:
        dst.write(wc, 1)
    overlay_for(tmp_path / "pond", "water_after")
    full = (np.array(Image.open(tmp_path / "pond" / "overlay_water_after.png"))[..., 3] > 0).sum()
    (tmp_path / "pond" / "overlay_water_after.png").unlink()
    overlay_for(tmp_path / "pond", "water_after", tmp_path / "wc.tif")
    masked = (np.array(Image.open(tmp_path / "pond" / "overlay_water_after.png"))[..., 3] > 0).sum()
    assert 0.4 < masked / full < 0.6  # about half the pond left


# ---- place search (Nominatim is replaced by a fake: tests must not use the internet)

NOMINATIM_REPLY = [{
    "name": "Hussain Sagar", "display_name": "Hussain Sagar, Hyderabad, Telangana, India",
    "type": "reservoir", "lon": "78.4735", "lat": "17.4239",
    "boundingbox": ["17.4130", "17.4370", "78.4600", "78.4860"],  # south, north, west, east
}]


def test_search_parses_and_adds_margin(client, monkeypatch):
    from server import geocode
    geocode.search.cache_clear()
    calls = []
    monkeypatch.setattr(geocode, "_fetch", lambda url, ua: calls.append(url) or NOMINATIM_REPLY)
    r = client.get("/search", params={"q": "Hussain  Sagar "})
    (hit,) = r.json()
    assert hit["name"] == "Hussain Sagar" and hit["kind"] == "reservoir"
    west, south, east, north = hit["bbox"]
    assert west < 78.46 and east > 78.486 and south < 17.413 and north > 17.437  # grown
    client.get("/search", params={"q": "hussain sagar"})  # same search, different spacing
    assert len(calls) == 1                                   # answered from the cache
    assert "Hussain+Sagar" in calls[0] or "hussain+sagar" in calls[0]


def test_search_failure_is_a_clear_error(client, monkeypatch):
    from server import geocode
    geocode.search.cache_clear()

    def down(url, ua):
        raise geocode.SearchError("place search is unavailable right now (timed out)")

    monkeypatch.setattr(geocode, "_fetch", down)
    r = client.get("/search", params={"q": "anything"})
    assert r.status_code == 502 and "unavailable" in r.json()["detail"]
    assert client.get("/search", params={"q": "x"}).status_code == 422  # too short


def test_requests_are_spaced_one_second_apart(monkeypatch):
    import time

    from server import geocode

    class FakeResponse:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self): return b"[]"

    monkeypatch.setattr(geocode.urllib.request, "urlopen", lambda req, timeout: FakeResponse())
    start = time.monotonic()
    geocode._fetch("http://example.invalid/a", "test")
    geocode._fetch("http://example.invalid/b", "test")
    assert time.monotonic() - start >= 0.95  # the second call waited its turn


def test_examples_are_installed_once_and_never_overwrite(settings, tmp_path):
    from pathlib import Path

    from server.examples import RESULT_FILES, install_examples

    src = tmp_path / "examples" / "pond"
    src.mkdir(parents=True)
    for f in RESULT_FILES:
        (src / f).write_text("example")
    (src / "summary.json").write_text(json.dumps({"lake": "pond"}))
    (src / "box.geojson").write_text("{}")
    (src / "frames").mkdir()
    (src / "frames" / "2019-01.webp").write_text("picture")
    settings["server"]["examples_dir"] = str(tmp_path / "examples")

    assert install_examples(settings) == ["pond"]
    out = Path(settings["change"]["out_dir"]) / "pond"
    assert (out / "change.tif").read_text() == "example"
    assert (out / "frames" / "2019-01.webp").read_text() == "picture"
    assert (Path(settings["area"]["requested_dir"]) / "pond.geojson").exists()

    (out / "change.tif").write_text("my own run")   # the user re-processed the lake
    assert install_examples(settings) == []          # already there: left alone
    assert (out / "change.tif").read_text() == "my own run"


def test_browsers_always_ask_for_the_newest_page(settings, tmp_path, monkeypatch):
    """Without this header a browser may keep showing the app as it was before an update."""
    dist = tmp_path / "web" / "dist"
    dist.mkdir(parents=True)
    (dist / "index.html").write_text("<h1>new version</h1>")
    (dist / "app.js").write_text("1")
    monkeypatch.setattr("server.api.ROOT", tmp_path)
    client = TestClient(create_app(settings))
    page = client.get("/")
    assert page.text == "<h1>new version</h1>" and page.headers["cache-control"] == "no-cache"
    assert client.get("/app.js").text == "1"
