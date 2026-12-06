"""Cut monthly composites into 128 x 128 px patches for labelling and training.

For every lake and every month in [patches] months:
  - tile the composite into non-overlapping squares (leftover edge strips are dropped),
  - skip squares with too much no-data,
  - save each square as a small GeoTIFF that still knows where it is on Earth, so QGIS can
    lay it exactly over Google's sharper imagery when you label it,
  - mark it train or test by lake ([split] test_lakes).
Writes data/patches/index.csv (one row per patch) and an overview PNG per lake.

Run:  uv run python -m labeling.export_patches
"""

import csv

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.windows import Window

from pipeline.composites import REFLECTANCE_BANDS
from pipeline.config import ROOT, lake_dir, list_lakes, load_settings
from pipeline.indices import mndwi


def patch_windows(height: int, width: int, size: int) -> list[tuple[int, int, Window]]:
    """Non-overlapping size x size squares, row by row. Returns (row, col, window)."""
    return [
        (r, c, Window(col_off=c * size, row_off=r * size, width=size, height=size))
        for r in range(height // size)
        for c in range(width // size)
    ]


def split_for(lake: str, settings: dict) -> str:
    return "test" if lake in settings["split"]["test_lakes"] else "train"


def export_month(settings: dict, lake: str, month: str) -> list[dict]:
    cfg = settings["patches"]
    split = split_for(lake, settings)
    out_dir = ROOT / cfg["out_dir"] / split / lake
    out_dir.mkdir(parents=True, exist_ok=True)
    src_path = lake_dir(settings, "composite", lake) / f"{month}.tif"

    rows = []
    with rasterio.open(src_path) as src:
        band_idx = [src.descriptions.index(b) + 1 for b in REFLECTANCE_BANDS]  # 1-based
        for r, c, win in patch_windows(src.height, src.width, cfg["size"]):
            data = src.read(band_idx, window=win)  # (6, 128, 128)
            nodata = float(np.isnan(data).any(axis=0).mean())
            water = mndwi(data[1], data[4])  # B03, B11
            row = {
                "patch_id": f"{lake}_{month}_r{r}_c{c}",
                # Same place, different month -> same location id. Seasons of one place
                # must stay together on one side of the split (by lake, they always do).
                "location_id": f"{lake}_r{r}_c{c}",
                "lake": lake, "month": month, "split": split, "row": r, "col": c,
                "nodata_frac": round(nodata, 3),
                # Rough water share from the baseline rule; helps pick a mix of patches.
                "water_frac_baseline": round(float(np.nanmean(water > 0)), 3),
                "exported": nodata <= cfg["max_nodata"],
            }
            rows.append(row)
            if not row["exported"]:
                continue
            profile = src.profile | {
                "driver": "GTiff", "width": cfg["size"], "height": cfg["size"],
                "count": len(REFLECTANCE_BANDS), "transform": src.window_transform(win),
                "compress": "DEFLATE", "tiled": False,
            }
            profile.pop("blockxsize", None), profile.pop("blockysize", None)
            with rasterio.open(out_dir / f"{row['patch_id']}.tif", "w", **profile) as dst:
                dst.write(data)
                dst.descriptions = tuple(REFLECTANCE_BANDS)
    return rows


def overview(settings: dict, lake: str, month: str, rows: list[dict], out) -> None:
    """True-colour image with the patch grid drawn on: r,c labels, red X = skipped."""
    size = settings["patches"]["size"]
    with rasterio.open(lake_dir(settings, "composite", lake) / f"{month}.tif") as src:
        rgb = np.dstack([src.read(src.descriptions.index(b) + 1) for b in ("B04", "B03", "B02")])
    rgb = np.nan_to_num(np.clip(rgb / 0.25, 0, 1))
    fig, ax = plt.subplots(figsize=(8, 8))
    ax.imshow(rgb)
    for p in rows:
        x, y = p["col"] * size, p["row"] * size
        ax.add_patch(plt.Rectangle((x, y), size, size, fill=False, edgecolor="white", lw=0.8))
        ax.text(x + 4, y + 14, f"{p['row']},{p['col']}", color="white", fontsize=7)
        if not p["exported"]:
            ax.plot([x, x + size], [y, y + size], color="red", lw=1)
            ax.plot([x, x + size], [y + size, y], color="red", lw=1)
    split = split_for(lake, settings)
    ax.set_title(f"{lake.title()} {month}: {sum(p['exported'] for p in rows)} patches "
                 f"({split.upper()})", loc="left", fontsize=10)
    ax.set_axis_off()
    fig.savefig(out, dpi=90, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    settings = load_settings()
    all_rows = []
    print(f"{'lake':<17}{'split':<7}{'month':<9}{'patches':>8}{'skipped':>9}")
    for lake in list_lakes(settings):
        for month in settings["patches"]["months"]:
            if not (lake_dir(settings, "composite", lake) / f"{month}.tif").exists():
                print(f"{lake:<17}  no composite for {month}, run pipeline.composites first")
                continue
            rows = export_month(settings, lake, month)
            all_rows += rows
            n = sum(r["exported"] for r in rows)
            print(f"{lake:<17}{split_for(lake, settings):<7}{month:<9}{n:>8}{len(rows) - n:>9}")
            prev = lake_dir(settings, "previews", lake) / f"patch_grid_{month}.png"
            overview(settings, lake, month, rows, prev)

    index = ROOT / settings["patches"]["out_dir"] / "index.csv"
    with open(index, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=all_rows[0].keys())
        writer.writeheader()
        writer.writerows(all_rows)
    exported = [r for r in all_rows if r["exported"]]
    for split in ("train", "test"):
        print(f"{split}: {sum(r['split'] == split for r in exported)} patches")
    print(f"Saved patches + {index.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
