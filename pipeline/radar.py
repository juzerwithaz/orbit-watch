"""Radar (Sentinel-1) for the months the optical images can't see.

Radar sends its own microwaves and listens for the echo, so cloud and darkness don't matter.
Still water acts like a mirror: the pulse bounces away and almost nothing comes back, so water
is dark. Land scatters the pulse in every direction, so some returns and it looks brighter.

How dark is "dark" differs per lake (wind, reeds, sand), so nothing is typed in by hand:
  1. the lake's own clear months teach the rule: there the optical images say which pixels
     were water, and the radar says what those pixels' echoes looked like
  2. the rule is tested on years it has not seen: each year is measured with a rule learned
     from the other years only, and compared with what the optical images saw
  3. only if that error is small enough (settings [radar] max_error) is radar used

Writes data/radar/<lake>/<month>.tif, adds "radar" to the lake's summary.json and draws
data/change/<lake>/frames/<month>.webp (pipeline/frames.py). Needs the change step first.

Run:  uv run python -m pipeline.radar --lake puzhal_lake
"""

import argparse
import json
import shutil
from collections import defaultdict

import numpy as np
import odc.stac
import planetary_computer
import rasterio
from pystac_client import Client
from scipy.ndimage import uniform_filter

from pipeline.change import PIXEL_HA, load_period
from pipeline.composites import configure_downloads, retrying
from pipeline.config import ROOT, add_lake_arg, lake_dir, load_aoi, load_settings
from pipeline.frames import draw_frame, photo, radar_picture
from pipeline.story import timeline
from pipeline.worldcover import composite_grid, worldcover_for

NO_ECHO = -32768  # nodata in the saved files
SMOOTH_PX = 5     # average over 5 x 5 pixels: radar images are grainy ("speckle")
MIN_COVERED = 0.95  # skip a month whose passes missed more than 5 % of the lake


def smooth(echo: np.ndarray) -> np.ndarray:
    """Saved radar month (2, H, W) -> calmer decibels, NaN where there was no echo.
    The averaging is done on real power, not on decibels: decibels are logarithms, and the
    average of logarithms is not the logarithm of the average."""
    missing = echo == NO_ECHO
    power = np.where(missing, 0, 10 ** (echo.astype(np.float32) / 1000))
    out = np.empty(echo.shape, np.float32)
    for band in range(len(echo)):
        share = uniform_filter((~missing[band]).astype(np.float32), SMOOTH_PX)
        with np.errstate(divide="ignore", invalid="ignore"):
            out[band] = 10 * np.log10(uniform_filter(power[band], SMOOTH_PX) / share)
    out[missing | ~np.isfinite(out)] = np.nan
    return out


def echo_sums(x: np.ndarray, water: np.ndarray) -> np.ndarray:
    """What the rule needs to know about one month: for land [0] and water [1], the number of
    pixels, the sum of their echoes and the sums of their products, as one 3 x 3 table.
    Tables of several months can simply be added up, so we never hold all pixels in memory.
    x: (2, N) decibels, water: (N,) True/False."""
    ones = np.vstack([np.ones(x.shape[1]), x]).astype(np.float64)
    return np.stack([ones[:, kind] @ ones[:, kind].T for kind in (~water, water)])


def learn(sums: np.ndarray) -> tuple[np.ndarray, float] | None:
    """The straight line in the VV/VH plane that best separates water from land (Fisher's
    linear discriminant, 1936). Returns (weights, offset), or None without examples of both."""
    n = sums[:, 0, 0]
    if n.min() < 100:
        return None
    mean = sums[:, 0, 1:] / n[:, None]
    spread = sum(s[1:, 1:] - k * np.outer(m, m) for s, k, m in zip(sums, n, mean)) / n.sum()
    weights = np.linalg.solve(spread, mean[1] - mean[0])
    return weights, float(-weights @ (mean[0] + mean[1]) / 2)


def is_water(x: np.ndarray, rule: tuple[np.ndarray, float]) -> np.ndarray:
    """True where the echo lies on the water side of the line (NaN = no echo = False)."""
    weights, offset = rule
    with np.errstate(invalid="ignore"):
        return weights[0] * x[0] + weights[1] * x[1] + offset > 0


def history(read_echo, months: list[str], truth: dict, zone: np.ndarray) -> dict | None:
    """Learn the rule from the clear months, test it, and measure every radar month.

    read_echo(month) -> that month's saved radar image
    truth            {month: (water, clear)} from the optical images, clear months only
    zone             True where the lake can be: only these pixels are looked at

    Returns {"error": typical (median) error as a share of the lake's full size,
    "worst_error": that of the worst month, "tested_months", "rule",
    "monthly": [{"month", "water_ha"}]}, or None if there is too little to learn."""
    def echo(month):
        return smooth(read_echo(month))[:, zone]

    full = np.percentile([water[zone].sum() for water, _ in truth.values()], 90) if truth else 0
    sums = {}
    for month in sorted(set(truth) & set(months)):
        water, clear = truth[month]
        x = echo(month)
        use = clear[zone] & np.isfinite(x).all(0)
        if use.mean() >= MIN_COVERED:
            sums[month] = echo_sums(x[:, use], water[zone][use])
    years = {m[:4] for m in sums}
    if len(years) < 2 or full == 0 or (rule := learn(sum(sums.values()))) is None:
        return None
    unseen = {y: learn(sum(s for m, s in sums.items() if m[:4] != y)) for y in years}

    monthly, errors = [], []
    for month in months:
        x = echo(month)
        if np.isfinite(x).all(0).mean() < MIN_COVERED:
            continue
        monthly.append({"month": month,
                        "water_ha": round(float(is_water(x, rule).sum()) * PIXEL_HA, 1)})
        if month in sums and unseen[month[:4]] is not None:
            found = is_water(x, unseen[month[:4]]).sum()
            errors.append(abs(found - truth[month][0][zone].sum()) / full)
    if not errors:
        return None
    return {"error": round(float(np.median(errors)), 3),
            "worst_error": round(float(max(errors)), 3), "tested_months": len(errors),
            "rule": rule, "monthly": monthly}


def build_radar(settings: dict, lake: str, years: list[str]) -> int:
    """One radar image per month (median of its passes) on the same pixel grid as the optical
    images: data/radar/<lake>/<month>.tif, bands VV and VH, in hundredths of a decibel.
    Months already saved are skipped. Returns the number of months built."""
    out_dir = lake_dir(settings, "radar", lake)
    out_dir.mkdir(parents=True, exist_ok=True)
    grid = composite_grid(settings, lake)
    configure_downloads()
    found = Client.open(settings["stac"]["url"]).search(
        collections=[settings["radar"]["collection"]], intersects=load_aoi(settings, lake),
        datetime=f"{min(years)}-01-01/{max(years)}-12-31")
    by_month = defaultdict(list)
    for item in found.items():
        by_month[f"{item.datetime:%Y-%m}"].append(item)

    built = 0
    for month, items in sorted(by_month.items()):
        path = out_dir / f"{month}.tif"
        if path.exists():
            continue

        def download():
            signed = [planetary_computer.sign(i) for i in items]  # fresh tokens every try
            return odc.stac.load(signed, bands=["vv", "vh"], geobox=grid, groupby="solar_day",
                                 resampling="bilinear", pool=settings["stac"]["download_threads"])

        ds = retrying(download, settings)
        bands = []
        for name in ("vv", "vh"):
            echo = ds[name].where(ds[name] > 0).median("time").values
            db = np.round(1000 * np.log10(echo))  # decibels x 100
            bands.append(np.where(np.isfinite(db), db, NO_ECHO).astype(np.int16))
        part = path.with_suffix(".part")  # a job stopped mid-write must not leave half a file
        with rasterio.open(part, "w", driver="GTiff", height=grid.shape[0], width=grid.shape[1],
                           count=2, dtype="int16", crs=grid.crs.to_wkt(), transform=grid.affine,
                           nodata=NO_ECHO, compress="deflate", predictor=2) as dst:
            dst.write(np.stack(bands))
        part.replace(path)
        built += 1
        print(f"  radar {month}: {ds.sizes['time']} passes", flush=True)
    print(f"Saved {built} radar months in {out_dir.relative_to(ROOT)}")
    return built


def run_radar(settings: dict, lake: str, progress=print) -> dict:
    """After the change step: add radar to the lake's summary.json, if it proves good enough
    there, and draw one picture per month. Returns the new summary."""
    folder = lake_dir(settings, "change", lake)
    summary = json.loads((folder / "summary.json").read_text())
    progress("radar images")
    build_radar(settings, lake, summary["before"] + summary["after"])

    progress("measuring with radar")
    radar_files = {p.stem: p for p in lake_dir(settings, "radar", lake).glob("*.tif")}
    years = sorted(int(y) for y in summary["before"] + summary["after"])
    months = sorted(m for m in radar_files if years[0] <= int(m[:4]) <= years[-1])

    def read_echo(month):
        with rasterio.open(radar_files[month]) as src:
            return src.read()

    min_seen = settings["story"]["min_seen"]
    trusted = {r["month"] for r in summary["monthly"] if r["seen"] >= min_seen}
    water, clear, used, profile = load_period(
        lake_dir(settings, "composite", lake), summary["before"] + summary["after"],
        settings["baseline"]["fixed_threshold"], settings["change"]["dark_floor"])
    roofs = worldcover_for(settings, lake) == settings["auto_labels"]["worldcover_builtup"]
    water &= ~roofs
    # shortcut: radar water only counts where the images saw water at least 1 month in 10, so a
    # flood beyond every shoreline seen so far is missed; upgrade if flood mapping is wanted.
    zone = water.sum(0) >= 0.1 * np.maximum(clear.sum(0), 1)
    truth = {m: (w, c) for m, w, c in zip(used, water, clear) if m in trusted}
    result = history(read_echo, months, truth, zone) if zone.any() else None
    rule = result.pop("rule") if result else None
    good = bool(result) and result["error"] <= settings["radar"]["max_error"]
    summary["radar"] = {"used": good} | (result or {})
    (folder / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"Radar: typical error {result['error']:.1%} of full size "
          f"(worst month {result['worst_error']:.0%}) over "
          f"{result['tested_months']} clear months, {'used' if good else 'NOT used'}"
          if result else "Radar: too little to learn from, not used")

    progress("drawing monthly pictures")
    frames = folder / "frames"
    shutil.rmtree(frames, ignore_errors=True)  # an old run may have had other months
    frames.mkdir()
    place = {"transform": profile["transform"], "crs": profile["crs"]}
    for row in timeline(summary, min_seen):
        month = row["month"]
        if row["source"] == "photo":
            with rasterio.open(lake_dir(settings, "composite", lake) / f"{month}.tif") as src:
                picture = photo(src.read([3, 2, 1]))  # B04, B03, B02 = red, green, blue
            lake_now = truth[month][0] & zone
        elif row["source"] == "radar":
            echo = smooth(read_echo(month))
            lake_now = is_water(echo, rule) & zone
            picture = radar_picture(echo, lake_now)
        else:
            continue
        draw_frame(picture, lake_now, **place, out=frames / f"{month}.webp")
    return summary


def main() -> None:
    settings = load_settings()
    parser = argparse.ArgumentParser()
    add_lake_arg(parser, settings)
    run_radar(settings, parser.parse_args().lake)


if __name__ == "__main__":
    main()
