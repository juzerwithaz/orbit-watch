"""Create the label files you will edit in QGIS: one GeoPackage per lake in labels/.

A GeoPackage (.gpkg) is a single file that holds several map layers. Each lake's file has:
  - "squares":          the squares to label (from labels/queue.csv), with their order;
  - "labels_2024_03",
    "labels_2024_08":   your label shapes for each month. Field "class": 1 water,
                        2 sand / bare soil, 3 built-up (see [classes] in settings).
                        Anything inside a square that you leave undrawn counts as 4 "other".
To save time, water shapes are pre-drawn from the simple water map (MNDWI > 0).
They are a starting point with known mistakes (roofs, shadows): you fix them.

Never overwrites an existing lake file (that would destroy your work) unless --force.

Run:  uv run python -m labeling.prepare_labels
"""

import argparse
import csv
from collections import defaultdict

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import shapes
from shapely.geometry import box, shape

from pipeline.config import ROOT, lake_dir, load_settings
from pipeline.indices import mndwi

LABELS_DIR = ROOT / "labels"


def layer_name(month: str) -> str:
    return "labels_" + month.replace("-", "_")  # "2024-03" -> "labels_2024_03"


def square_geometry(src, row: int, col: int, size: int):
    """The square's outline in map coordinates (metres, UTM)."""
    left, top = src.transform * (col * size, row * size)
    return box(left, top - size * src.res[1], left + size * src.res[0], top)


MIN_PREFILL_PIXELS = 5  # drop pre-drawn blobs smaller than this (specks from roofs/noise)


def prefill_water(src, row: int, col: int, size: int) -> list:
    """Water shapes inside one square, from MNDWI > 0, ignoring tiny specks."""
    win = rasterio.windows.Window(col * size, row * size, size, size)
    green = src.read(src.descriptions.index("B03") + 1, window=win)
    swir = src.read(src.descriptions.index("B11") + 1, window=win)
    water = (mndwi(green, swir) > 0).astype(np.uint8)
    # shapes() traces the outline of each connected group of water pixels -> polygons.
    min_area = MIN_PREFILL_PIXELS * src.res[0] * src.res[1]  # in m^2
    polys = (shape(geom) for geom, v in
             shapes(water, mask=water == 1, transform=src.window_transform(win)) if v == 1)
    return [p for p in polys if p.area >= min_area]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="overwrite existing label files")
    args = parser.parse_args()

    settings = load_settings()
    size = settings["patches"]["size"]
    months = settings["patches"]["months"]
    with open(LABELS_DIR / "queue.csv") as f:
        queue = list(csv.DictReader(f))

    locations = defaultdict(dict)  # lake -> {(row, col): first order number}
    split_of = {}
    for q in queue:
        r, c = (int(x[1:]) for x in q["patch_id"].split("_")[-2:])  # "..._r2_c3"
        locations[q["lake"]].setdefault((r, c), int(q["order"]))
        split_of[q["lake"]] = q["split"]

    for lake, squares in sorted(locations.items()):
        out = LABELS_DIR / f"{lake}.gpkg"
        if out.exists() and not args.force:
            print(f"{lake}: {out.name} already exists, kept as is (use --force to rebuild)")
            continue
        out.unlink(missing_ok=True)
        comp = lake_dir(settings, "composite", lake)

        with rasterio.open(comp / f"{months[0]}.tif") as src:
            crs = src.crs
            sq = gpd.GeoDataFrame(
                [{"location_id": f"{lake}_r{r}_c{c}", "order": o, "split": split_of[lake],
                  "geometry": square_geometry(src, r, c, size)}
                 for (r, c), o in sorted(squares.items(), key=lambda kv: kv[1])],
                crs=crs)
        sq.to_file(out, layer="squares", driver="GPKG")

        n_shapes = 0
        for month in months:
            rows = []
            with rasterio.open(comp / f"{month}.tif") as src:
                for (r, c) in squares:
                    for geom in prefill_water(src, r, c, size):
                        rows.append({"class": 1, "source": "prefill", "geometry": geom})
            gpd.GeoDataFrame(rows, columns=["class", "source", "geometry"], crs=crs) \
                .to_file(out, layer=layer_name(month), driver="GPKG")
            n_shapes += len(rows)
        print(f"{lake}: {len(squares)} squares, {n_shapes} pre-drawn water shapes -> "
              f"{out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
