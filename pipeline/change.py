"""Lasting change in water between two periods, using WATER FREQUENCY.

For every pixel and every clear month: water or not (MNDWI > threshold, the no-ML rule).
Water frequency = months it was water / months we could see it, per period (e.g. 2019-2020
vs 2023-2024). Then, per pixel:
  lost water  usually water before (>= 75 %), rarely water now (<= 25 %)
  new water   the reverse
  permanent   usually water in both periods
  wetter      none of the above, but water at least 30 points MORE often now (e.g. 0 % -> 50 %:
              a new pond that is often weed-covered, or a lake that now holds water longer)
  drier       the same, 30 points LESS often
  no lasting change   everything else (dry land, or water that comes and goes as before)
The same idea as the JRC Global Surface Water maps (Pekel et al., 2016, Nature).
Months flagged "too cloudy" in summary.csv are skipped. Specks under min_pixels are dropped.
New, permanent and wetter water on ESA WorldCover built-up pixels is ignored (dark roofs can
look like water); lost and drier water is always kept.

Writes data/change/<lake>/: frequency_before.tif, frequency_after.tif, change.tif,
summary.json (hectares per class, plus water area for every clear month) and change_map.png.

Run:  uv run python -m pipeline.change [--lake chembarambakkam]
"""

import argparse
import csv
import json
import shutil

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch

from labeling.auto_labels import drop_small
from pipeline.config import ROOT, add_lake_arg, lake_dir, load_settings
from pipeline.indices import mndwi
from pipeline.worldcover import worldcover_for

NODATA, LOST, NEW, PERMANENT, NO_CHANGE, WETTER, DRIER = 0, 1, 2, 3, 4, 5, 6
CHANGE_NAMES = {LOST: "lost water", DRIER: "drier", NEW: "new water", WETTER: "wetter",
                PERMANENT: "permanent water", NO_CHANGE: "no lasting change"}
# Warm = less water (red lost, orange drier), cool = more or kept (dark blue new, teal wetter,
# light blue permanent). Checked: every PAIR stays distinguishable, also for colour-blind eyes.
CHANGE_COLOURS = {LOST: "#d6453d", DRIER: "#e8a33d", NEW: "#1d4f9c", WETTER: "#21a08b",
                  PERMANENT: "#6aaee6"}


PIXEL_HA = 100 / 10_000  # one 10 m pixel = 100 m2 = 0.01 ha


def monthly_water(water: np.ndarray, clear: np.ndarray, months: list[str],
                  builtup: np.ndarray | None = None,
                  lake_area: np.ndarray | None = None) -> list[dict]:
    """The lake's story over time: for each month, hectares of water in the whole box, and
    `seen`: the share of the LAKE AREA (pixels that are water at least now and then) we could
    see. Cloud or a shadow over dry hills hides no water, so only the lake area counts. A month
    seen only 80 % has water hidden under cloud, so its area is too low; whoever reads this
    list should treat it with care."""
    if builtup is not None:
        water = water & ~builtup  # dark roofs are not water
    if lake_area is None or not lake_area.any():
        lake_area = np.ones(water.shape[1:], bool)
    return [{"month": m, "water_ha": round(float(w.sum()) * PIXEL_HA, 1),
             "seen": round(float(c[lake_area].mean()), 3)}
            for m, w, c in zip(months, water, clear)]


def water_frequency(water: np.ndarray, clear: np.ndarray, min_clear: int) -> np.ndarray:
    """water, clear: (months, H, W) True/False. Returns (H, W) share of clear months that
    were water, 0..1; NaN where fewer than min_clear clear months."""
    seen = clear.sum(0)
    wet = (water & clear).sum(0)
    with np.errstate(divide="ignore", invalid="ignore"):
        freq = wet / seen
    freq[seen < min_clear] = np.nan
    return freq.astype(np.float32)


def no_signal(green: np.ndarray, floor: float) -> np.ndarray:
    """True where green is at the floor: too dark to measure.

    Images processed before 2022 cut every value below zero off at the lowest storable
    reflectance (0.0001). Very dark, clear water in winter (low sun) falls below zero after
    the atmosphere correction, so green lands on that floor while SWIR, lifted a little by
    light from the nearby shore, can stay just above it: MNDWI = (G-S)/(G+S) then says "not
    water" (about -1) for water. Since January 2022 values below zero are kept, so recent
    winters are fine, and the two periods would look different for no real reason.
    Real land is never that dark in green, so such a pixel-month is "unknown", like a cloud."""
    return green <= floor


def classify_change(before: np.ndarray, after: np.ndarray, often: float, rarely: float,
                    min_pixels: int, builtup: np.ndarray | None = None,
                    shift: float = 1.0, mostly: float | None = None) -> np.ndarray:
    """Two frequency maps -> (H, W) uint8 change codes (see CHANGE_NAMES; 0 = no data).
    builtup: optional True/False map of buildings; new, permanent and wetter water there are
    ignored (roofs that look like water), lost and drier never are.
    shift: the smallest rise/fall in frequency counted as wetter/drier (1.0 = never).
    mostly: closes a gap between the rules. A pixel that is water 65-74 % of months before and
    100 % after is neither permanent (below `often` before) nor wetter (rise under `shift`),
    so it would show as a hole in the lake. If it is water at least `mostly` of the time in
    BOTH periods and `often` in at least one, it counts as permanent. Checked last, so a real
    rise or fall still shows as wetter/drier. None = off."""
    roofs = np.zeros(before.shape, bool) if builtup is None else builtup
    out = np.full(before.shape, NO_CHANGE, np.uint8)
    with np.errstate(invalid="ignore"):  # NaN compares as False: handled below
        out[(before >= often) & (after >= often) & ~roofs] = PERMANENT
        lost = drop_small((before >= often) & (after <= rarely), min_pixels)
        # Remove roofs BEFORE dropping specks, so a roof's leftover edge can't survive alone.
        new = drop_small((before <= rarely) & (after >= often) & ~roofs, min_pixels)
        # Wetter / drier only where none of the stronger labels already applies.
        unlabelled = (out == NO_CHANGE) & ~lost & ~new
        wetter = drop_small(unlabelled & (after - before >= shift) & ~roofs, min_pixels)
        drier = drop_small(unlabelled & (before - after >= shift), min_pixels)
        steady = np.zeros(before.shape, bool)
        if mostly is not None:
            steady = (unlabelled & ~wetter & ~drier & ~roofs & (before >= mostly)
                      & (after >= mostly) & ((before >= often) | (after >= often)))
    out[wetter], out[drier], out[steady] = WETTER, DRIER, PERMANENT
    out[lost], out[new] = LOST, NEW
    out[np.isnan(before) | np.isnan(after)] = NODATA
    return out


def load_period(folder, years: list[str], threshold: float, dark_floor: float = 0.0,
                ) -> tuple[np.ndarray, np.ndarray, list[str], dict]:
    """Water and clear stacks for every usable month in the given years.
    dark_floor: pixels with green at or below this are "unknown" (see no_signal)."""
    with open(folder / "summary.csv") as f:
        cloudy = {r["month"] for r in csv.DictReader(f) if r["too_cloudy"] == "True"}
    months = sorted(p.stem for p in folder.glob("*.tif") if p.stem[:4] in years)
    used = [m for m in months if m not in cloudy]
    water, clear, profile = [], [], None
    for m in used:
        with rasterio.open(folder / f"{m}.tif") as src:
            green, swir = src.read(2), src.read(5)  # B03, B11
            if profile is None:
                profile = src.profile
            elif src.shape != (profile["height"], profile["width"]):
                raise ValueError(f"{m}.tif is on a different grid from the other months")
        ok = np.isfinite(green) & np.isfinite(swir)
        with np.errstate(invalid="ignore"):
            ok &= ~no_signal(green, dark_floor)
        clear.append(ok)
        water.append(ok & (mndwi(green, swir) > threshold))
    if not used:
        raise SystemExit(f"No usable months for {years} in {folder}: download them first.")
    return np.stack(water), np.stack(clear), used, profile


def grey_background(path) -> np.ndarray:
    """True-colour image as soft grey, so the coloured change stands out on top of it."""
    with rasterio.open(path) as src:
        rgb = np.stack([src.read(b) for b in (3, 2, 1)], -1)  # B04 B03 B02
    grey = np.nan_to_num(np.clip(rgb.mean(-1) / 0.25, 0, 1), nan=1.0)
    return 0.35 + 0.6 * grey  # lighten: the background is context, not the message


def plot_change(freqs: dict, change: np.ndarray, background: np.ndarray, summary: dict,
                out) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.6))
    for ax, period in zip(axes[:2], ("before", "after")):
        im = ax.imshow(freqs[period], cmap="Blues", vmin=0, vmax=1, interpolation="nearest")
        ax.set_title(f"Water frequency {'-'.join(summary[period])}\n"
                     "share of clear months each pixel was water", loc="left", fontsize=11)
    fig.colorbar(im, ax=axes[:2], fraction=0.025, pad=0.02, format=lambda v, _: f"{v:.0%}")

    ax = axes[2]
    ax.imshow(background, cmap="gray", vmin=0, vmax=1, interpolation="nearest")
    rgba = np.zeros(change.shape + (4,))
    for code, colour in CHANGE_COLOURS.items():
        rgba[change == code] = matplotlib.colors.to_rgba(colour)
    ax.imshow(rgba, interpolation="nearest")
    ha = summary["hectares"]
    ax.legend(handles=[Patch(color=CHANGE_COLOURS[c], label=f"{CHANGE_NAMES[c]}  {ha[CHANGE_NAMES[c]]:,.0f} ha")
                       for c in CHANGE_COLOURS],
              loc="lower left", frameon=True, framealpha=0.9, fontsize=9)
    ax.set_title(f"Detected lasting change\n{'-'.join(summary['before'])} vs "
                 f"{'-'.join(summary['after'])}", loc="left", fontsize=11)
    for a in axes:
        a.set_xticks([]), a.set_yticks([])
    fig.savefig(out, dpi=110, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    settings = load_settings()
    parser = argparse.ArgumentParser()
    add_lake_arg(parser, settings)
    run_change(settings, parser.parse_args().lake)


def run_change(settings: dict, lake: str, before: list[str] | None = None,
               after: list[str] | None = None) -> dict:
    """Change for one lake; before/after = lists of years (default: from settings)."""
    cfg = settings["change"] | {k: v for k, v in (("before", before), ("after", after)) if v}
    threshold = settings["baseline"]["fixed_threshold"]
    comp_dir, out_dir = lake_dir(settings, "composite", lake), lake_dir(settings, "change", lake)
    out_dir.mkdir(parents=True, exist_ok=True)

    builtup = None
    if cfg["ignore_water_on_builtup"]:
        builtup = worldcover_for(settings, lake) == settings["auto_labels"]["worldcover_builtup"]
    freqs, used, stacks = {}, {}, {}
    for period in ("before", "after"):
        water, clear, used[period], profile = load_period(comp_dir, cfg[period], threshold,
                                                          cfg.get("dark_floor", 0.0))
        freqs[period] = water_frequency(water, clear, cfg["min_clear_months"])
        stacks[period] = water, clear
        print(f"{period}: {len(used[period])} clear months used ({', '.join(cfg[period])})")
    # Lake area: water at least `rarely` (a quarter) of the time in either period.
    with np.errstate(invalid="ignore"):
        lake_area = (freqs["before"] >= cfg["rarely"]) | (freqs["after"] >= cfg["rarely"])
    monthly = [row for period in ("before", "after")
               for row in monthly_water(*stacks[period], used[period], builtup, lake_area)]
    del stacks, water, clear  # both periods' stacks are big: free them now
    change = classify_change(freqs["before"], freqs["after"], cfg["often"], cfg["rarely"],
                             cfg["min_pixels"], builtup, cfg["shift"], cfg.get("mostly"))

    base = profile | {"count": 1, "driver": "GTiff", "compress": "deflate"}
    for period, freq in freqs.items():
        with rasterio.open(out_dir / f"frequency_{period}.tif", "w",
                           **base | {"dtype": "float32", "nodata": np.nan}) as dst:
            dst.write(freq, 1)
    with rasterio.open(out_dir / "change.tif", "w", **base | {"dtype": "uint8", "nodata": 0}) as dst:
        dst.write(change, 1)

    summary = {"lake": lake, "before": cfg["before"], "after": cfg["after"],
               "months_used": used,
               "hectares": {n: round(float((change == c).sum() * PIXEL_HA), 1)
                            for c, n in CHANGE_NAMES.items()},
               "monthly": monthly}
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    # The monthly pictures belong to the old numbers; pipeline.radar draws them again.
    shutil.rmtree(out_dir / "frames", ignore_errors=True)
    # Background: the clearest recent month.
    clearest = max(used["after"], key=lambda m: np.isfinite(
        rasterio.open(comp_dir / f"{m}.tif").read(2)).mean())
    plot_change(freqs, change, grey_background(comp_dir / f"{clearest}.tif"), summary,
                out_dir / "change_map.png")
    for name, ha in summary["hectares"].items():
        print(f"  {name:<20}{ha:>10.1f} ha")
    print(f"Saved in {out_dir.relative_to(ROOT)}")
    return summary


if __name__ == "__main__":
    main()
