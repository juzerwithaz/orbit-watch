"""Set up the "from scratch" test squares: a few test-lake places with EMPTY label layers.

Why: the main test labels were made by correcting the automatic shapes, so they lean
towards the rules (anchoring bias) and can't fairly judge rules vs model. These squares are
drawn on empty layers, never seeing the rules' or the model's answer, so neither has a head
start. Small, but fair.

Places are picked at random (fixed seed) from the test lake's queue, with a mix of scenes:
3 shoreline ("some water"), 2 dry land, 1 mostly water. Each in both months.

Writes:
  labels/<lake>_scratch.gpkg      squares + empty labels_2024_03 / labels_2024_08
  labels/queue_scratch.csv        the squares to draw, with todo/done
Never overwrites an existing scratch file.

Run:  uv run python -m labeling.prepare_scratch
Then: & "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" labeling/make_qgis_project.py puzhal_scratch
"""

import csv

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio

from labeling.prepare_labels import LABELS_DIR, layer_name, square_geometry
from pipeline.config import ROOT, lake_dir, load_settings

MIX = {"some_water": 3, "no_water": 2, "mostly_water": 1}


def pick(places: dict[str, str], mix: dict[str, int], seed: int) -> list[str]:
    """places: location_id -> kind. Returns location ids following the mix, repeatably."""
    rng = np.random.default_rng(seed)
    chosen = []
    for kind, n in mix.items():
        pool = sorted(loc for loc, k in places.items() if k == kind)
        chosen += list(rng.choice(pool, size=min(n, len(pool)), replace=False))
    return chosen


def main() -> None:
    settings = load_settings()
    lake = settings["split"]["test_lakes"][0]
    gpkg = LABELS_DIR / f"{lake}_scratch.gpkg"
    queue_path = LABELS_DIR / "queue_scratch.csv"
    if gpkg.exists() or queue_path.exists():
        raise SystemExit(f"{gpkg.name} / {queue_path.name} already exist: not overwriting.")

    with open(LABELS_DIR / "queue.csv") as f:
        main_queue = [q for q in csv.DictReader(f) if q["lake"] == lake]
    places = {q["patch_id"].replace(f"_{q['month']}", ""): q["kind"] for q in main_queue}
    chosen = pick(places, MIX, settings["labeling"]["seed"])

    size, months = settings["patches"]["size"], settings["patches"]["months"]
    with rasterio.open(lake_dir(settings, "composite", lake) / f"{months[0]}.tif") as src:
        crs = src.crs
        rows = []
        for i, loc in enumerate(chosen, 1):
            r, c = (int(x[1:]) for x in loc.split("_")[-2:])
            rows.append({"location_id": loc, "order": i, "split": "test", "kind": places[loc],
                         "geometry": square_geometry(src, r, c, size)})
    gpd.GeoDataFrame(rows, crs=crs).to_file(gpkg, layer="squares", driver="GPKG")
    empty = gpd.GeoDataFrame({"class": pd.Series(dtype="int32"),
                              "source": pd.Series(dtype="str")},
                             geometry=gpd.GeoSeries([], crs=crs))
    for month in months:
        empty.to_file(gpkg, layer=layer_name(month), driver="GPKG", geometry_type="Polygon")

    queue = [{"order": 2 * i + j + 1, "patch_id": f"{lake}_{m}_{loc.removeprefix(lake + '_')}",
              "lake": lake, "month": m, "split": "test", "kind": places[loc], "status": "todo"}
             for i, loc in enumerate(chosen) for j, m in enumerate(months)]
    with open(queue_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=queue[0].keys())
        writer.writeheader()
        writer.writerows(queue)
    for q in queue:
        print(f"{q['order']:>3}  {q['patch_id']:<26} {q['kind']}")
    print(f"Saved {gpkg.relative_to(ROOT)} and {queue_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
