"""Put the auto labels into a lake's QGIS label file as shapes, ready to be checked by hand.

Used for the test lake: instead of drawing every square from scratch, you open it in QGIS
with water, sand / bare soil and built-up already drawn, and only fix what's wrong.
"Other" is not drawn: as always, undrawn = 4 other.

Pixels -> shapes is "vectorising" (the reverse of rasterize_labels). Each shape gets
source = "auto"; anything you draw yourself gets source = "manual".

Safety: refuses if the lake's file already contains hand-drawn shapes (source "manual"),
so it can never wipe your work.

Run:  uv run python -m labeling.load_auto_shapes --lake puzhal
"""

import argparse

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import shapes
from shapely.geometry import shape

from labeling.prepare_labels import LABELS_DIR, MIN_PREFILL_PIXELS, layer_name
from pipeline.config import ROOT, add_lake_arg, load_settings

DRAWN_CLASSES = (1, 2, 3)  # water, sand / bare soil, built-up


def vectorise(labels: np.ndarray, transform, pixel_area: float) -> list[dict]:
    """One shape per connected group of same-class pixels, ignoring tiny specks."""
    drawn = np.isin(labels, DRAWN_CLASSES)
    rows = []
    for geom, cls in shapes(labels, mask=drawn, transform=transform):
        poly = shape(geom)
        if poly.area >= MIN_PREFILL_PIXELS * pixel_area:
            rows.append({"class": int(cls), "source": "auto", "geometry": poly})
    return rows


def main() -> None:
    settings = load_settings()
    parser = argparse.ArgumentParser()
    add_lake_arg(parser, settings)
    args = parser.parse_args()
    gpkg = LABELS_DIR / f"{args.lake}.gpkg"
    months = settings["patches"]["months"]

    for month in months:
        existing = gpd.read_file(gpkg, layer=layer_name(month))
        if (existing["source"] == "manual").any():
            raise SystemExit(f"{gpkg.name} {layer_name(month)} has hand-drawn shapes: "
                             "not touching it.")

    squares = gpd.read_file(gpkg, layer="squares")
    auto_dir = ROOT / settings["auto_labels"]["out_dir"]
    for month in months:
        rows = []
        for loc in squares["location_id"]:
            rc = loc.removeprefix(f"{args.lake}_")  # "r2_c3"
            path = auto_dir / f"{args.lake}_{month}_{rc}.tif"
            with rasterio.open(path) as src:
                rows += vectorise(src.read(1), src.transform, abs(src.res[0] * src.res[1]))
        out = gpd.GeoDataFrame(rows, columns=["class", "source", "geometry"], crs=squares.crs)
        out.to_file(gpkg, layer=layer_name(month), driver="GPKG", mode="w")
        counts = out["class"].value_counts().sort_index().to_dict()
        print(f"{args.lake} {month}: {len(out)} shapes in {len(squares)} squares "
              f"(by class: {counts})")


if __name__ == "__main__":
    main()
