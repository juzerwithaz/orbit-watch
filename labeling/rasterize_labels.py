"""Turn your label shapes into pixel labels (masks) for training.

For every square marked "done" in labels/queue.csv: start with 4 "other" everywhere,
burn your shapes in drawing order (what you drew last wins where shapes overlap),
and set pixels with no satellite data to 0 "unlabelled". Writes one GeoTIFF per square to
data/labels/masks/<patch_id>.tif, on exactly the same grid as the image square.

Run:  uv run python -m labeling.rasterize_labels
      uv run python -m labeling.rasterize_labels --scratch   (the from-scratch test squares:
      labels/queue_scratch.csv + labels/<lake>_scratch.gpkg -> data/labels/masks_scratch)
"""

import argparse
import csv

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import rasterize
from shapely import make_valid

from labeling.prepare_labels import LABELS_DIR, layer_name
from pipeline.config import ROOT, load_settings

OTHER, UNLABELLED = 4, 0


def burn(shapes_gdf: gpd.GeoDataFrame, transform, size: int, nodata: np.ndarray) -> np.ndarray:
    """Shapes -> (size, size) uint8 label array."""
    shapes_gdf = shapes_gdf.sort_index()  # drawing order: later shapes overwrite earlier ones
    # A shape saved without picking a class has class = empty (NaN): skip it, it says nothing.
    shapes_gdf = shapes_gdf[shapes_gdf["class"].notna()]
    # Hand-drawn shapes sometimes cross over themselves ("bow-tie" outlines), which makes
    # them invalid. make_valid() splits them into proper pieces covering the same area.
    pairs = [(make_valid(geom), int(cls))
             for geom, cls in zip(shapes_gdf.geometry, shapes_gdf["class"])
             if geom is not None and not geom.is_empty]
    # A pixel gets a shape's class if the pixel's CENTRE is inside the shape.
    labels = rasterize(pairs, out_shape=(size, size), transform=transform, fill=OTHER,
                       dtype="uint8") if pairs else np.full((size, size), OTHER, np.uint8)
    labels[nodata] = UNLABELLED
    return labels


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scratch", action="store_true", help="the from-scratch test squares")
    args = parser.parse_args()
    suffix = "_scratch" if args.scratch else ""
    settings = load_settings()
    with open(LABELS_DIR / f"queue{suffix}.csv") as f:
        done = [q for q in csv.DictReader(f) if q["status"] == "done"]
    out_dir = ROOT / "data" / "labels" / f"masks{suffix}"
    out_dir.mkdir(parents=True, exist_ok=True)

    cache = {}
    for q in done:
        key = (q["lake"], q["month"])
        if key not in cache:
            cache[key] = gpd.read_file(LABELS_DIR / f"{q['lake']}{suffix}.gpkg",
                                       layer=layer_name(q["month"]))
            if (n := cache[key]["class"].isna().sum()):
                print(f"Warning: {n} shape(s) with no class in {q['lake']} "
                      f"{q['month']}, skipped. Pick a class for them in QGIS.")
        image = ROOT / settings["patches"]["out_dir"] / q["split"] / q["lake"] / \
            f"{q['patch_id']}.tif"
        with rasterio.open(image) as src:
            nodata = np.isnan(src.read()).any(axis=0)
            labels = burn(cache[key], src.transform, src.width, nodata)
            profile = src.profile | {"count": 1, "dtype": "uint8", "nodata": None}
        with rasterio.open(out_dir / f"{q['patch_id']}.tif", "w", **profile) as dst:
            dst.write(labels, 1)
    print(f"Wrote {len(done)} label masks to {out_dir.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
