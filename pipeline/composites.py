"""Step 5: one clean, cloud-free image per month (median composite).

For each month: load every date, convert to reflectance, blank out masked pixels,
take the per-pixel median over the month, save as a Cloud-Optimized GeoTIFF.
Also writes summary.csv with how much of each month we could actually see.

Run:  uv run python -m pipeline.composites [--lake puzhal] [--start 2024-03-01 --end 2024-03-31]
"""

import argparse
import csv
import time
import warnings
from collections import defaultdict

import numpy as np
import odc.stac
import planetary_computer
import rasterio.errors
import rioxarray  # noqa: F401  (importing it adds the .rio tools to xarray objects)
import xarray as xr

from pipeline.cloud_mask import invalid_mask
from pipeline.config import ROOT, add_lake_arg, lake_dir, load_aoi, load_settings
from pipeline.load_scene import find_items, load_items

REFLECTANCE_BANDS = ["B02", "B03", "B04", "B08", "B11", "B12"]


def dn_offset(item) -> float:
    """ESA adds +1000 to every value from processing baseline 04.00 (Jan 2022) onwards."""
    baseline = float(item.properties["s2:processing_baseline"])
    return -1000.0 if baseline >= 4.0 else 0.0


def to_reflectance(ds: xr.Dataset, items: list) -> xr.Dataset:
    """Digital numbers -> surface reflectance (0..1): (DN + offset) / 10000, per date."""
    offsets = {it.datetime.date(): dn_offset(it) for it in items}
    per_day = xr.DataArray(
        [offsets[t.date()] for t in ds.time.to_index()], dims="time", coords={"time": ds.time}
    )
    out = ds[REFLECTANCE_BANDS].where(ds[REFLECTANCE_BANDS] > 0)  # 0 = no data -> NaN
    return (out + per_day) / 10000.0


def mask_clouds(refl: xr.Dataset, scl: xr.DataArray, cfg: dict) -> tuple[xr.Dataset, xr.DataArray]:
    """Set cloudy pixels to NaN on every date. Returns (masked data, clear True/False per date)."""
    # The buffer (dilation) works on one 2-D image at a time, so loop over dates.
    invalid = np.stack([
        invalid_mask(scl.isel(time=i).values.astype(np.uint8), cfg["classes"], cfg["buffer_px"])
        for i in range(scl.sizes["time"])
    ])
    clear = xr.DataArray(~invalid, dims=scl.dims, coords=scl.coords)
    return refl.where(clear), clear


def build_month(items: list, settings: dict, aoi: dict) -> tuple[xr.Dataset, dict]:
    items = [planetary_computer.sign(it) for it in items]  # fresh tokens for this month
    ds = load_items(items, settings, aoi)
    refl = to_reflectance(ds, items)
    masked, clear = mask_clouds(refl, ds["SCL"], settings["cloud_mask"])

    with warnings.catch_warnings():
        # A pixel cloudy on every date gives "All-NaN slice": expected, it stays NaN.
        warnings.simplefilter("ignore", RuntimeWarning)
        # Median, not mean: a cloud the mask missed is one very bright value, and the
        # middle value of several dates ignores it, while a mean would be dragged up.
        composite = masked.median("time", skipna=True)

    clear_count = clear.sum("time")  # how many clear looks each pixel got this month
    composite["clear_count"] = clear_count.astype("float32")
    stats = {
        "n_dates": ds.sizes["time"],
        "valid_fraction": float((clear_count > 0).mean()),
        "mean_clear_looks": float(clear_count.mean()),
    }
    return composite.astype("float32"), stats


def configure_downloads(forget_failures: bool = False) -> None:
    """GDAL (the library under rasterio) reads the files over HTTP. cloud_defaults turns on
    settings tuned for cloud storage (fewer, smarter requests). GDAL_HTTP_MAX_RETRY re-tries a
    request that got a busy-server answer (e.g. 503), but NOT one that couldn't connect at all.

    forget_failures: GDAL remembers a file it failed to open as "does not exist" for the rest
    of the process, so a plain retry after a Wi-Fi drop fails at once. CPL_VSIL_CURL_NON_CACHED
    tells it not to trust what it remembered about online (/vsicurl/) files."""
    extra = {"CPL_VSIL_CURL_NON_CACHED": "/vsicurl/"} if forget_failures else {}
    odc.stac.configure_rio(cloud_defaults=True, GDAL_HTTP_MAX_RETRY=5, GDAL_HTTP_RETRY_DELAY=3,
                           **extra)


# Errors a dropped connection causes: can't open a file (RasterioIOError, also an OSError),
# or a file cut off half-way while it is being read (WarpOperationError).
NETWORK_ERRORS = (OSError, rasterio.errors.RasterioError)


def build_month_retrying(items: list, settings: dict, aoi: dict) -> tuple[xr.Dataset, dict]:
    return retrying(lambda: build_month(items, settings, aoi), settings)


def retrying(download, settings: dict):
    """download(), tried again after a network failure: wait, then retry all of it.
    The wait doubles each time (30 s, 60 s, 120 s), as a Wi-Fi drop can last a minute.
    Only after the last try does the error stop the job; months already saved stay saved."""
    tries = settings["stac"].get("retries", 3)
    wait = settings["stac"].get("retry_wait_seconds", 30)
    for attempt in range(tries + 1):
        try:
            result = download()
            if attempt:
                configure_downloads()  # back to normal caching: faster
            return result
        except NETWORK_ERRORS as e:
            if attempt == tries:
                raise
            pause = wait * 2 ** attempt
            print(f"  download failed ({type(e).__name__}); trying this month again in "
                  f"{pause} s ({attempt + 1} of {tries})")
            time.sleep(pause)
            configure_downloads(forget_failures=True)


def save_cog(composite: xr.Dataset, path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # COG = a normal GeoTIFF arranged in tiles + zoomed-out copies, so a web map can
    # fetch only the part and zoom level it needs instead of the whole file.
    composite.rio.to_raster(path, driver="COG", compress="DEFLATE")


def write_summary(path, rows: list[dict]) -> None:
    """Merge new month rows into summary.csv, so building only some months keeps the rest."""
    merged = {}
    if path.exists():
        with open(path) as f:
            merged = {r["month"]: r for r in csv.DictReader(f)}
    merged.update({r["month"]: r for r in rows})
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(merged[m] for m in sorted(merged))


def build_composites(settings: dict, lake: str, start: str, end: str,
                     skip_existing: bool = False) -> int:
    """Build (and save) every month between start and end. skip_existing: leave months that
    already have a file alone, so a re-run only downloads what's missing. Returns months built."""
    aoi = load_aoi(settings, lake)
    out_dir = lake_dir(settings, "composite", lake)
    min_valid = settings["composite"]["min_valid_fraction"]

    configure_downloads()

    by_month = defaultdict(list)
    for it in find_items(settings, aoi, f"{start}/{end}", sign=False):
        by_month[f"{it.datetime:%Y-%m}"].append(it)

    rows = []
    print(f"{'month':<9}{'dates':>6}{'valid %':>9}{'clear looks':>13}  flag")
    for month, items in sorted(by_month.items()):
        if skip_existing and (out_dir / f"{month}.tif").exists():
            continue
        composite, stats = build_month_retrying(items, settings, aoi)
        save_cog(composite, out_dir / f"{month}.tif")
        too_cloudy = stats["valid_fraction"] < min_valid
        rows.append({"month": month, **stats, "too_cloudy": too_cloudy})
        print(f"{month:<9}{stats['n_dates']:>6}{100 * stats['valid_fraction']:>9.1f}"
              f"{stats['mean_clear_looks']:>13.1f}  {'TOO CLOUDY' if too_cloudy else ''}")

    if rows:
        write_summary(out_dir / "summary.csv", rows)
    print(f"Saved {len(rows)} composites in {out_dir.relative_to(ROOT)}")
    return len(rows)


def main() -> None:
    settings = load_settings()
    parser = argparse.ArgumentParser()
    add_lake_arg(parser, settings)
    parser.add_argument("--start", default=settings["search"]["start"], help="YYYY-MM-DD")
    parser.add_argument("--end", default=settings["search"]["end"], help="YYYY-MM-DD")
    args = parser.parse_args()
    build_composites(settings, args.lake, args.start, args.end)


if __name__ == "__main__":
    main()
