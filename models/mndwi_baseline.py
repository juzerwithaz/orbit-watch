"""MNDWI baseline: a water mask with no machine learning, just a threshold.

Every later model has to beat this. For each monthly composite:
  MNDWI = (B03 - B11) / (B03 + B11), water = MNDWI > threshold.
The threshold is either fixed (same for all months) or chosen per month with Otsu.

Run:  uv run python -m models.mndwi_baseline [--lake puzhal]
"""

import argparse
import csv

import numpy as np
import rasterio

from pipeline.config import ROOT, add_lake_arg, lake_dir, load_settings
from pipeline.indices import mndwi

WATER, LAND, NODATA = 1, 0, 255  # values stored in the mask files


def otsu_threshold(values: np.ndarray, bins: int = 256, value_range=(-1.0, 1.0)) -> float:
    """Otsu's method: the threshold that best splits values into two groups.

    Try every possible cut of the histogram. For each, compute the "between-class variance"
    w0 * w1 * (mean0 - mean1)^2, where w0/w1 = share of values below/above the cut.
    It is large when both groups are big AND their averages are far apart. Pick the cut
    where it's largest. Works well when the histogram has two humps (water and land).
    """
    values = values[np.isfinite(values)]  # ignore NaN (no data)
    counts, edges = np.histogram(values, bins=bins, range=value_range)
    centers = (edges[:-1] + edges[1:]) / 2
    p = counts / counts.sum()  # share of pixels in each bin

    w0 = np.cumsum(p)                 # share at or below each cut
    w1 = 1.0 - w0                     # share above
    cum_mean = np.cumsum(p * centers)
    mean0 = cum_mean / np.where(w0 > 0, w0, 1)
    mean1 = (cum_mean[-1] - cum_mean) / np.where(w1 > 0, w1, 1)
    between = w0 * w1 * (mean0 - mean1) ** 2
    # If the humps are fully separated, every cut inside the empty gap scores the same.
    # argmax would pick the first one (hugging the land hump); take the middle instead.
    best = np.flatnonzero(between >= between.max() * (1 - 1e-9))
    return float(edges[best].mean() + edges[1] - edges[0])  # cut = upper edge of the bin(s)


def water_mask(index: np.ndarray, threshold: float) -> np.ndarray:
    """1 = water, 0 = land, 255 = no data (NaN in the composite)."""
    mask = np.where(index > threshold, WATER, LAND).astype(np.uint8)
    mask[~np.isfinite(index)] = NODATA
    return mask


def area_km2(mask: np.ndarray, value: int, pixel_m: float) -> float:
    return float((mask == value).sum() * pixel_m**2 / 1e6)  # m^2 -> km^2


def save_mask(mask: np.ndarray, like_path, out_path) -> None:
    """Write the mask as a COG on exactly the same grid as the composite it came from."""
    with rasterio.open(like_path) as src:
        profile = src.profile
    profile.update(driver="COG", count=1, dtype="uint8", nodata=NODATA, compress="DEFLATE")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out_path, "w", **profile) as dst:
        dst.write(mask, 1)


def run(settings: dict, lake: str) -> list[dict]:
    comp_dir = lake_dir(settings, "composite", lake)
    cfg = settings["baseline"]
    out_dir = lake_dir(settings, "baseline", lake)
    pixel_m = settings["grid"]["resolution"]

    with open(comp_dir / "summary.csv") as f:
        months = list(csv.DictReader(f))

    rows = []
    for m in months:
        path = comp_dir / f"{m['month']}.tif"
        with rasterio.open(path) as src:
            bands = {name: src.read(i + 1) for i, name in enumerate(src.descriptions)}
        index = mndwi(bands["B03"], bands["B11"])

        otsu_t = otsu_threshold(index)
        fixed = water_mask(index, cfg["fixed_threshold"])
        otsu = water_mask(index, otsu_t)
        chosen = otsu if cfg["method"] == "otsu" else fixed
        save_mask(chosen, path, out_dir / f"{m['month']}_water.tif")

        rows.append({
            "month": m["month"],
            "too_cloudy": m["too_cloudy"],
            "otsu_threshold": round(otsu_t, 3),
            "water_km2_fixed": round(area_km2(fixed, WATER, pixel_m), 2),
            "water_km2_otsu": round(area_km2(otsu, WATER, pixel_m), 2),
            "nodata_km2": round(area_km2(fixed, NODATA, pixel_m), 2),
        })

    with open(out_dir / "water_area.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return rows


def main() -> None:
    settings = load_settings()
    parser = argparse.ArgumentParser()
    add_lake_arg(parser, settings)
    lake = parser.parse_args().lake
    rows = run(settings, lake)
    fixed_t = settings["baseline"]["fixed_threshold"]
    print(f"{'month':<9}{'otsu t':>8}{f'water fixed>{fixed_t:g}':>17}{'water otsu':>12}"
          f"{'no data':>9}  (km2)")
    for r in rows:
        flag = "  TOO CLOUDY" if r["too_cloudy"] == "True" else ""
        print(f"{r['month']:<9}{r['otsu_threshold']:>8.3f}{r['water_km2_fixed']:>17.2f}"
              f"{r['water_km2_otsu']:>12.2f}{r['nodata_km2']:>9.2f}{flag}")
    print(f"\nSaved masks ({settings['baseline']['method']}) + water_area.csv in "
          f"{lake_dir(settings, 'baseline', lake).relative_to(ROOT)}")


if __name__ == "__main__":
    main()
