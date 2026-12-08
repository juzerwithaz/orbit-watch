"""Draw "weak" labels automatically for every exported square (patch).

Weak labels = cheap labels from simple rules: a bit wrong in places, but free and plenty.
They are for TRAINING only. The test lake is hand-checked, because scores must be measured
against the truth, not against these rules.

Rules, first match wins (thresholds in [auto_labels] in config/settings.toml):
  no satellite data          -> 0 unlabelled (ignored in training)
  MNDWI > 0                  -> 1 water        (this month's image: water moves by season)
  WorldCover built-up        -> 3 built-up     (2021 map: buildings barely change)
  few plants, bright, not wet -> 2 sand / bare soil
  anything else              -> 4 other

Writes data/labels/auto/<patch_id>.tif on the same grid as each patch.

Run:  uv run python -m labeling.auto_labels
"""

import csv

import numpy as np
import rasterio
from rasterio.windows import from_bounds
from scipy import ndimage

from pipeline.config import ROOT, lake_dir, load_settings
from pipeline.indices import mndwi, ndvi

UNLABELLED, WATER, BARE, BUILT, OTHER = 0, 1, 2, 3, 4


def drop_small(mask: np.ndarray, min_pixels: int) -> np.ndarray:
    """Remove connected blobs smaller than min_pixels (e.g. one bright roof = not 'sand')."""
    blobs, n = ndimage.label(mask)
    if n == 0:
        return mask
    sizes = np.bincount(blobs.ravel())
    keep = sizes >= min_pixels
    keep[0] = False  # 0 = background
    return keep[blobs]


def auto_label(bands: np.ndarray, worldcover: np.ndarray, cfg: dict) -> np.ndarray:
    """bands: (6, H, W) reflectance B02 B03 B04 B08 B11 B12. Returns (H, W) uint8 classes."""
    blue, green, red, nir, swir1, _ = bands
    wet = mndwi(green, swir1) > cfg["water_mndwi"]
    built = (worldcover == cfg["worldcover_builtup"]) & ~wet
    bare = (ndvi(red, nir) < cfg["bare_max_ndvi"]) & (red > cfg["bare_min_red"]) & ~wet & ~built
    bare = drop_small(bare, cfg["min_bare_pixels"])

    labels = np.full(red.shape, OTHER, np.uint8)
    labels[bare] = BARE
    labels[built] = BUILT
    labels[wet] = WATER
    labels[np.isnan(bands).any(axis=0)] = UNLABELLED
    return labels


def main() -> None:
    settings = load_settings()
    cfg = settings["auto_labels"]
    out_dir = ROOT / cfg["out_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(ROOT / settings["patches"]["out_dir"] / "index.csv") as f:
        patches = [p for p in csv.DictReader(f) if p["exported"] == "True"]

    totals = {}
    for p in patches:
        image = ROOT / settings["patches"]["out_dir"] / p["split"] / p["lake"] / \
            f"{p['patch_id']}.tif"
        wc_path = lake_dir(settings, "worldcover", p["lake"]).with_suffix(".tif")
        with rasterio.open(image) as src, rasterio.open(wc_path) as wc:
            bands = src.read()
            # Cut the same square out of the lake's WorldCover map (same grid, so exact).
            window = from_bounds(*src.bounds, wc.transform).round_offsets().round_lengths()
            labels = auto_label(bands, wc.read(1, window=window), cfg)
            profile = src.profile | {"count": 1, "dtype": "uint8", "nodata": None}
        with rasterio.open(out_dir / f"{p['patch_id']}.tif", "w", **profile) as dst:
            dst.write(labels, 1)
        counts = totals.setdefault(p["split"], np.zeros(5, int))
        counts += np.bincount(labels.ravel(), minlength=5)

    names = settings["classes"]
    print(f"Wrote {len(patches)} label files to {out_dir.relative_to(ROOT)}")
    for split, counts in totals.items():
        shares = ", ".join(f"{names[str(c)]} {counts[c] / counts.sum():.0%}" for c in range(5))
        print(f"  {split}: {shares}")


if __name__ == "__main__":
    main()
