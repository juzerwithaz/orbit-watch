"""Step 6: one picture showing every monthly composite: true colour + MNDWI water index.

A quick visual sanity check of the whole year before any modelling.

Run:  uv run python -m pipeline.monthly_grid [--lake puzhal]
"""

import argparse
import csv

import matplotlib

matplotlib.use("Agg")  # draw to a file, no window needed
import matplotlib.pyplot as plt
import numpy as np
import rasterio

from pipeline.config import ROOT, add_lake_arg, lake_dir, load_settings
from pipeline.indices import mndwi


def read_bands(path) -> dict:
    """Read a composite GeoTIFF into {band name: 2-D array}."""
    with rasterio.open(path) as src:
        return {name: src.read(i + 1) for i, name in enumerate(src.descriptions)}


def true_colour(b: dict) -> np.ndarray:
    # Same fixed scale for every month (reflectance 0..0.25 -> dark..bright), so months
    # are comparable. No per-image stretch here: that would hide real brightness changes.
    rgb = np.dstack([b["B04"], b["B03"], b["B02"]]) / 0.25
    return np.nan_to_num(np.clip(rgb, 0, 1))  # NaN (no clear look) -> black


def main() -> None:
    settings = load_settings()
    parser = argparse.ArgumentParser()
    add_lake_arg(parser, settings)
    lake = parser.parse_args().lake
    comp_dir = lake_dir(settings, "composite", lake)
    with open(comp_dir / "summary.csv") as f:
        summary = list(csv.DictReader(f))

    # 2 panels per month, 2 months per row: [colour, MNDWI, colour, MNDWI].
    n_rows = (len(summary) + 1) // 2
    fig, axes = plt.subplots(n_rows, 4, figsize=(13, 3.2 * n_rows), squeeze=False)
    for ax in axes.flat:
        ax.axis("off")  # hide unused panels; used ones are switched back on below
    for i, row in enumerate(summary):
        b = read_bands(comp_dir / f"{row['month']}.tif")
        ax_rgb, ax_w = axes[i // 2, (i % 2) * 2], axes[i // 2, (i % 2) * 2 + 1]

        ax_rgb.imshow(true_colour(b))
        water = mndwi(b["B03"], b["B11"])
        # Red-Blue colour map: blue = positive (water), red = negative (land), white ~ 0.
        cmap = plt.get_cmap("RdBu").copy()
        cmap.set_bad("lightgrey")  # NaN = no clear look: grey, so it isn't confused with 0
        im = ax_w.imshow(water, cmap=cmap, vmin=-0.6, vmax=0.6)

        cloudy = row["too_cloudy"] == "True"
        label = (f"{row['month']}  valid {100 * float(row['valid_fraction']):.0f}%"
                 f"  looks {float(row['mean_clear_looks']):.1f}")
        ax_rgb.set_title(label + ("\nTOO CLOUDY" if cloudy else "\n"),
                         fontsize=9, color="red" if cloudy else "black", loc="left")
        ax_w.set_title("MNDWI\n(blue = water, grey = no data)", fontsize=9, loc="left")
        for ax in (ax_rgb, ax_w):
            ax.axis("on")
            ax.set_xticks([]), ax.set_yticks([])

    fig.colorbar(im, ax=axes, shrink=0.25, label="MNDWI")
    out = lake_dir(settings, "previews", lake) / "monthly_grid.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=80, bbox_inches="tight")
    print(f"Saved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
