"""The web API. It never does slow work itself: it reads results and adds jobs; the worker
(server/worker.py) does the processing.

  GET  /lakes                  processed lakes with their headline numbers
  GET  /lakes/{name}           one lake's summary (hectares, months used, its story)
  GET  /lakes/{name}/map.png   its change map (figure with 3 panels)
  GET  /lakes/{name}/overlay/{layer}.png   change / water_before / water_after, ready to
                                           lay on a web map
  GET  /lakes/{name}/frames/{month}.webp   that month's photo or radar picture
  GET  /lakes/{name}/at?lon=..&lat=..       water frequency and change at one point
  GET  /lakes/{name}/wikipedia     the start of its Wikipedia article (background, not ours)
  GET  /search?q=Hussain Sagar  find a place by name (OpenStreetMap), with a ready box
  POST /jobs                   "process this box": replies at once with a job id
  GET  /jobs/{id}              queued / running (+ stage) / done / failed (+ error)

Run:  uv run uvicorn server.api:app --reload
Then open http://127.0.0.1:8000/docs for a page where you can try every address.
Once the web app is built (web/dist), the same server also serves it at http://127.0.0.1:8000/
"""

import json
import re

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from pipeline.config import ROOT, lake_dir, lake_file, load_aoi, load_settings
from pipeline.process_lake import check_request
from pipeline.story import key_figures, lake_story, timeline
from server import db, geocode, wikipedia
from server.examples import install_examples
from server.overlay import LAYERS, overlay_for, values_at


MONTH = re.compile(r"\d{4}-\d{2}")


class JobRequest(BaseModel):
    """What a client sends to POST /jobs. FastAPI checks the types for us (a missing name or
    a bbox of 3 numbers is refused with a 422 error before our code runs)."""
    name: str = Field(examples=["bellandur"])
    bbox: list[float] | None = Field(default=None, min_length=4, max_length=4,
                                     examples=[[77.64, 12.91, 77.69, 12.95]])
    before: list[str] | None = Field(default=None, examples=[["2019", "2020"]])
    after: list[str] | None = Field(default=None, examples=[["2023", "2024"]])


def box_of(settings: dict, name: str) -> list[float] | None:
    """[west, south, east, north] of a known lake, or None if the name is new."""
    if not lake_file(settings, name).exists():
        return None
    lons, lats = zip(*load_aoi(settings, name)["coordinates"][0])
    return [min(lons), min(lats), max(lons), max(lats)]


def create_app(settings: dict | None = None) -> FastAPI:
    """Build the app. Tests pass their own settings (a temporary database and folders)."""
    settings = settings or load_settings()
    conn = db.connect(ROOT / settings["server"]["db_path"])
    change_dir = ROOT / settings["change"]["out_dir"]
    if copied := install_examples(settings):
        print(f"Added example lakes: {', '.join(copied)}")
    app = FastAPI(title="OrbitWatch", description="Detected lasting change in lake water, "
                  "from free Sentinel-2 images. Reports detected change only.")

    def summary(name: str) -> dict:
        path = change_dir / name / "summary.json"
        if not path.exists():
            raise HTTPException(404, f"No results for lake '{name}' yet")
        return json.loads(path.read_text())

    def measured(s: dict) -> list[dict]:
        """The lake's timeline; "frame" says whether a month has a picture. Results made
        before the monthly list existed have none."""
        if "monthly" not in s:
            return []
        frames = change_dir / s["lake"] / "frames"
        return [r | {"frame": (frames / f"{r['month']}.webp").exists()}
                for r in timeline(s, settings["story"]["min_seen"])]

    @app.get("/lakes")
    def list_lakes() -> list[dict]:
        out = []
        for path in sorted(change_dir.glob("*/summary.json")):
            s = json.loads(path.read_text())
            rows = measured(s)
            photos = [r["month"] for r in rows if r["frame"] and r["source"] == "photo"]
            out.append({"name": s["lake"], "before": s["before"], "after": s["after"],
                        "hectares": s["hectares"],
                        "figures": key_figures(rows, s["before"], s["after"]),
                        "cover": photos[-1] if photos else None})  # its latest clear photo
        return out

    @app.get("/lakes/{name}")
    def get_lake(name: str) -> dict:
        s = summary(name)
        # Written here, not saved: changing a story rule needs no re-processing.
        rows, story = measured(s), []
        if rows:
            cfg = {k: v for k, v in settings["story"].items() if k != "min_seen"}
            story = lake_story(rows, s["before"], s["after"], **cfg,
                               radar_error=(s.get("radar") or {}).get("error", 0.0))
        # All layers share one grid, so one set of corners fits them all.
        return s | {"bbox": box_of(settings, name), "story": story, "timeline": rows,
                    "figures": key_figures(rows, s["before"], s["after"]),
                    "overlay_corners": overlay_for(change_dir / name),
                    "layers": list(LAYERS)}

    @app.get("/lakes/{name}/map.png")
    def get_map(name: str):
        summary(name)  # 404 if there are no results
        return FileResponse(change_dir / name / "change_map.png", media_type="image/png")

    @app.get("/lakes/{name}/overlay/{layer}.png")
    def get_overlay(name: str, layer: str):
        summary(name)
        if layer not in LAYERS:
            raise HTTPException(404, f"No layer '{layer}': use one of {', '.join(LAYERS)}")
        # Make it if it's missing or out of date (water layers hide roofs, like the change).
        overlay_for(change_dir / name, layer, lake_dir(settings, "worldcover", name).with_suffix(".tif"),
                    settings["auto_labels"]["worldcover_builtup"])
        return FileResponse(change_dir / name / f"overlay_{layer}.png", media_type="image/png")

    @app.get("/lakes/{name}/frames/{month}.webp")
    def get_frame(name: str, month: str):
        summary(name)
        path = change_dir / name / "frames" / f"{month}.webp"
        if not MONTH.fullmatch(month) or not path.exists():
            raise HTTPException(404, f"No picture of '{name}' for {month}")
        return FileResponse(path, media_type="image/webp")

    @app.get("/lakes/{name}/at")
    def get_point(name: str, lon: float, lat: float) -> dict:
        summary(name)
        if (values := values_at(change_dir / name, lon, lat)) is None:
            raise HTTPException(404, "That point is outside this lake's area")
        return values

    @app.get("/lakes/{name}/wikipedia")
    def get_wikipedia(name: str) -> dict | None:
        """The start of the lake's Wikipedia article, or null if none fits (not an error)."""
        summary(name)
        bbox, cfg = box_of(settings, name), settings["wikipedia"]
        if bbox is None:
            return None  # no box: we can't check the article is about this place
        try:
            return wikipedia.background(name, tuple(bbox), cfg["url"], cfg["user_agent"],
                                        cfg["sentences"], cfg["max_km"])
        except wikipedia.WikipediaError as e:
            raise HTTPException(502, str(e))

    @app.get("/search")
    def search_place(q: str = Query(min_length=2, max_length=200)) -> list[dict]:
        cfg = settings["geocode"]
        try:
            # Tidy the text first, so "Hussain  Sagar " and "hussain sagar" share one cache entry.
            return list(geocode.search(" ".join(q.split()).lower(), cfg["url"], cfg["user_agent"],
                                       cfg["max_results"], cfg["margin"]))
        except geocode.SearchError as e:
            raise HTTPException(502, str(e))  # 502 = a service we depend on failed

    @app.post("/jobs", status_code=202)
    def post_job(req: JobRequest, response: Response) -> dict:
        before = req.before or settings["change"]["before"]
        after = req.after or settings["change"]["after"]
        try:
            check_request(req.name, req.bbox, before, after, settings["process"]["max_area_km2"])
        except ValueError as e:
            raise HTTPException(422, str(e))
        known = box_of(settings, req.name)
        if known is None and req.bbox is None:
            raise HTTPException(422, f"unknown lake '{req.name}': send a bbox")
        if known is not None and req.bbox is not None and \
                any(abs(a - b) > 1e-6 for a, b in zip(known, req.bbox)):
            raise HTTPException(409, f"the name '{req.name}' is already used for another box")
        # Same lake and periods already queued, running or done: reuse it (200, not 202).
        if (existing := db.find_job(conn, req.name, before, after)) is not None:
            response.status_code = 200
            return existing
        return db.create_job(conn, req.name, req.bbox, before, after)

    @app.get("/jobs/{job_id}")
    def get_job(job_id: int) -> dict:
        if (job := db.get_job(conn, job_id)) is None:
            raise HTTPException(404, f"No job {job_id}")
        return job

    # The built web app (npm run build -> web/dist). Mounted last, so the API addresses above
    # win; any other path gets the app's files.
    web = ROOT / "web" / "dist"
    if web.exists():
        # "no-cache" = ask every time whether the page is still the newest. The files it loads
        # have new names after every build, so those may be kept.
        @app.get("/", include_in_schema=False)
        def page() -> FileResponse:
            return FileResponse(web / "index.html", headers={"Cache-Control": "no-cache"})

        app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app


app = create_app()
