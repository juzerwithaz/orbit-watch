"""Charts for the MNDWI baseline: water area per month, and MNDWI histograms with thresholds.

Run after models.mndwi_baseline:  uv run python -m models.baseline_charts [--lake puzhal]
"""

import argparse
import csv

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio

from models.mndwi_baseline import otsu_threshold
from pipeline.config import ROOT, add_lake_arg, lake_dir, load_settings
from pipeline.indices import mndwi

FIXED_COLOUR, OTSU_COLOUR = "#257de0", "#f47230"  # validated categorical slots 1 and 2
INK, MUTED, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"


def style(ax) -> None:
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def area_chart(rows: list[dict], fixed_t: float, lake: str, out) -> None:
    months = [r["month"][5:] for r in rows]  # "2024-03" -> "03"
    cloudy = np.array([r["too_cloudy"] == "True" for r in rows])
    fig, ax = plt.subplots(figsize=(8, 4.2))
    style(ax)
    for key, colour, name in [("water_km2_fixed", FIXED_COLOUR, f"Fixed (MNDWI > {fixed_t:g})"),
                              ("water_km2_otsu", OTSU_COLOUR, "Otsu (per month)")]:
        y = np.array([float(r[key]) for r in rows])
        # Don't draw the line through cloudy months: a dip to ~0 there is missing data,
        # not missing water. NaN makes matplotlib leave a gap.
        ax.plot(months, np.where(cloudy, np.nan, y), color=colour, linewidth=2, label=name,
                zorder=2)
        # Filled dot = trustworthy month; hollow dot = too cloudy, area is a big underestimate.
        ax.scatter(np.array(months)[~cloudy], y[~cloudy], s=40, color=colour, zorder=3,
                   edgecolor="white", linewidth=1.5)
        ax.scatter(np.array(months)[cloudy], y[cloudy], s=40, facecolor="white",
                   edgecolor=colour, linewidth=1.5, zorder=3)
    ax.set_ylim(0, None)
    ax.set_ylabel("Water area (km²)", color=INK, fontsize=10)
    ax.set_xlabel("Month of 2024", color=INK, fontsize=10)
    ax.set_title(f"{lake.title()}: water area per month, MNDWI baseline",
                 loc="left", color=INK, fontsize=11)
    ax.legend(frameon=False, fontsize=9, loc="lower left")
    ax.text(0.99, 0.02, "hollow dot = too cloudy (area undercounted)", transform=ax.transAxes,
            ha="right", va="bottom", fontsize=8, color=MUTED)
    fig.savefig(out, dpi=110, bbox_inches="tight")
    plt.close(fig)


def histogram_chart(comp_dir, months: list[str], fixed_t: float, out) -> None:
    """Small multiples: one MNDWI histogram per month, with both thresholds marked."""
    fig, axes = plt.subplots(1, len(months), figsize=(4.2 * len(months), 3.4), sharey=True,
                             squeeze=False)
    axes = axes[0]
    for ax, month in zip(axes, months):
        with rasterio.open(comp_dir / f"{month}.tif") as src:
            b = {n: src.read(i + 1) for i, n in enumerate(src.descriptions)}
        index = mndwi(b["B03"], b["B11"])
        values = index[np.isfinite(index)]
        otsu_t = otsu_threshold(index)
        style(ax)
        ax.hist(values, bins=120, range=(-0.8, 0.8), color="#9bbfe8", edgecolor="white",
                linewidth=0.3)
        ax.axvline(fixed_t, color=FIXED_COLOUR, linewidth=2, linestyle="--")
        ax.axvline(otsu_t, color=OTSU_COLOUR, linewidth=2)
        top = ax.get_ylim()[1]
        ax.text(fixed_t + 0.02, top * 0.92, f"fixed {fixed_t:g}", color=INK, fontsize=8)
        # Put the Otsu label on the side away from the fixed line so they don't collide.
        left = otsu_t < fixed_t
        ax.text(otsu_t + (-0.02 if left else 0.02), top * 0.80, f"Otsu {otsu_t:.2f}",
                color=INK, fontsize=8, ha="right" if left else "left")
        ax.text(-0.75, top * 0.92, "land", color=MUTED, fontsize=9)
        ax.text(0.45, top * 0.92, "water", color=MUTED, fontsize=9)
        ax.set_title(month, loc="left", color=INK, fontsize=10)
        ax.set_xlabel("MNDWI", color=INK, fontsize=9)
    axes[0].set_ylabel("Pixels", color=INK, fontsize=9)
    fig.savefig(out, dpi=110, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    settings = load_settings()
    parser = argparse.ArgumentParser()
    add_lake_arg(parser, settings)
    parser.add_argument("--hist-months", default="2024-03,2024-08",
                        help="months to show as histograms, comma-separated")
    args = parser.parse_args()

    fixed_t = settings["baseline"]["fixed_threshold"]
    with open(lake_dir(settings, "baseline", args.lake) / "water_area.csv") as f:
        rows = list(csv.DictReader(f))
    previews = lake_dir(settings, "previews", args.lake)
    previews.mkdir(parents=True, exist_ok=True)
    area_chart(rows, fixed_t, args.lake, previews / "water_area.png")
    have = {r["month"] for r in rows}
    months = [m for m in args.hist_months.split(",") if m in have]
    histogram_chart(lake_dir(settings, "composite", args.lake), months, fixed_t,
                    previews / "mndwi_histograms.png")
    print(f"Saved water_area.png and mndwi_histograms.png in {previews.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
