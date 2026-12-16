"""One command for any lake: box in, change map out.

  1. Save the lake's box as data/lakes/<name>.geojson (requested lakes never train the model).
  2. Download and build the monthly cloud-free images for every year of both periods.
     Months already built are skipped, so a re-run only fetches what's missing.
  3. Water frequency per period, lasting change, map and summary (pipeline.change).
  4. Radar for the months cloud hid and the years in between, if it proves good enough for
     this lake, and one picture per month (pipeline.radar).

The web app's worker will call process_lake() with exactly these inputs.

Run:  uv run python -m pipeline.process_lake --name bellandur
          --bbox 77.64 12.91 77.69 12.95 --before 2019 2020 --after 2023 2024
      (--bbox = west south east north, in degrees; leave it out to re-run a known lake)
"""

import argparse
import json
import math
import re
import time

from pipeline.change import run_change
from pipeline.composites import build_composites
from pipeline.config import ROOT, lake_file, load_settings
from pipeline.radar import run_radar

NAME = re.compile(r"[a-z0-9_]{2,40}")


def box_area_km2(west: float, south: float, east: float, north: float) -> float:
    """Approximate area of a lon/lat box. One degree of latitude is ~111 km everywhere; one
    degree of longitude shrinks towards the poles by cos(latitude)."""
    mid_lat = math.radians((south + north) / 2)
    return (east - west) * 111.32 * math.cos(mid_lat) * (north - south) * 111.32


def check_request(name: str, bbox: list[float] | None, before: list[str], after: list[str],
                  max_area_km2: float) -> None:
    """Raise ValueError with a plain message if the request can't be processed."""
    if not NAME.fullmatch(name):
        raise ValueError("name: 2-40 characters, lowercase letters, digits or _")
    if bbox is not None:
        west, south, east, north = bbox
        if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
            raise ValueError("bbox must be west south east north, with west < east, south < north")
        if (area := box_area_km2(*bbox)) > max_area_km2:
            raise ValueError(f"box is {area:.0f} km2, the limit is {max_area_km2:.0f} km2")
    years = [int(y) for y in before + after]
    if min(years) < 2019:
        # Planetary Computer's processed (L2A) Sentinel-2 archive is complete from late 2018.
        raise ValueError("years must be 2019 or later")
    if max(int(y) for y in before) >= min(int(y) for y in after):
        raise ValueError("every 'before' year must come before every 'after' year")


def save_box(settings: dict, name: str, bbox: list[float]) -> None:
    west, south, east, north = bbox
    ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    path = ROOT / settings["area"]["requested_dir"] / f"{name}.geojson"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [{
        "type": "Feature", "properties": {"name": name},
        "geometry": {"type": "Polygon", "coordinates": [ring]}}]}, indent=2))


def process_lake(settings: dict, name: str, bbox: list[float] | None, before: list[str],
                 after: list[str], progress=print) -> dict:
    """progress(text) is called at each stage; the worker uses it to update the job."""
    check_request(name, bbox, before, after, settings["process"]["max_area_km2"])
    if bbox is not None:
        save_box(settings, name, bbox)
    elif not lake_file(settings, name).exists():
        raise ValueError(f"unknown lake '{name}': give --bbox")

    t0 = time.time()
    for year in sorted(set(before + after)):
        progress(f"monthly images {year}")
        build_composites(settings, name, f"{year}-01-01", f"{year}-12-31", skip_existing=True)
    progress("finding change")
    run_change(settings, name, before, after)
    summary = run_radar(settings, name, progress)
    print(f"Done in {(time.time() - t0) / 60:.0f} min")
    return summary


def main() -> None:
    settings = load_settings()
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True, help="short id, e.g. bellandur")
    parser.add_argument("--bbox", nargs=4, type=float, metavar=("WEST", "SOUTH", "EAST", "NORTH"))
    parser.add_argument("--before", nargs="+", default=settings["change"]["before"])
    parser.add_argument("--after", nargs="+", default=settings["change"]["after"])
    args = parser.parse_args()
    try:
        process_lake(settings, args.name, args.bbox, args.before, args.after)
    except ValueError as e:
        raise SystemExit(f"Can't process this lake: {e}")


if __name__ == "__main__":
    main()
