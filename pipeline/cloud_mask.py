"""Step 4: mask clouds, cloud shadows and cirrus using Sentinel-2's SCL layer.

SCL (Scene Classification Layer) comes with every L2A image: ESA's processor labels each
pixel with a class code. We use it to decide which pixels we can trust.

Run:  uv run python -m pipeline.cloud_mask --date 2024-03-10 [--lake puzhal]
"""

import argparse

import numpy as np
from scipy.ndimage import binary_dilation

from pipeline.config import ROOT, add_lake_arg, lake_dir, load_aoi, load_settings
from pipeline.load_scene import find_items, load_items, save_png, true_colour

SCL_NAMES = {
    0: "no data", 1: "saturated/defective", 2: "dark area", 3: "cloud shadow",
    4: "vegetation", 5: "bare soil/built", 6: "water", 7: "unclassified",
    8: "cloud medium prob", 9: "cloud high prob", 10: "thin cirrus", 11: "snow/ice",
}


def invalid_mask(scl: np.ndarray, classes: list[int], buffer_px: int) -> np.ndarray:
    """True where we can NOT trust the pixel (cloud, shadow, ...), False where it's clear."""
    mask = np.isin(scl, classes)
    if buffer_px > 0:
        # Dilation = grow every masked blob outward by buffer_px pixels in all directions.
        # SCL is made at 20 m and cloud edges are fuzzy, so the haze around a cloud is often
        # labelled "clear". Growing the mask is a cheap, standard fix.
        mask = binary_dilation(mask, iterations=buffer_px)
    return mask


def valid_fraction(invalid: np.ndarray) -> float:
    """Share of pixels we can use (0..1). Later this decides if a month is too cloudy."""
    return 1.0 - invalid.mean()  # mean of a True/False array = share of True


def main() -> None:
    settings = load_settings()
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default="2024-03-10", help="YYYY-MM-DD")
    add_lake_arg(parser, settings)
    args = parser.parse_args()
    aoi = load_aoi(settings, args.lake)
    cfg = settings["cloud_mask"]
    scene = load_items(find_items(settings, aoi, args.date), settings, aoi).isel(time=0)
    scl = scene["SCL"].values.astype(np.uint8)  # class codes are small whole numbers

    print(f"SCL classes on {args.date}:")
    codes, counts = np.unique(scl, return_counts=True)
    for code, n in zip(codes, counts):
        flag = "  <- masked" if code in cfg["classes"] else ""
        print(f"  {code:>2} {SCL_NAMES[code]:<20}{100 * n / scl.size:>6.1f} %{flag}")

    no_buffer = invalid_mask(scl, cfg["classes"], buffer_px=0)
    buffered = invalid_mask(scl, cfg["classes"], cfg["buffer_px"])
    print(f"\nValid pixels, no buffer:          {100 * valid_fraction(no_buffer):.1f} %")
    print(f"Valid pixels, {cfg['buffer_px']} px buffer:        {100 * valid_fraction(buffered):.1f} %")

    # Before | after, side by side. Masked pixels in magenta; the extra pixels the buffer
    # added in cyan, so we can see what it catches.
    before = true_colour(scene, clear=~buffered)  # ~ means NOT: brighten using clear pixels
    after = before.copy()
    after[buffered & ~no_buffer] = [0, 255, 255]
    after[no_buffer] = [255, 0, 255]
    gap = np.full((before.shape[0], 10, 3), 255, np.uint8)
    out = lake_dir(settings, "previews", args.lake) / f"{args.date}_cloud_mask.png"
    save_png(np.hstack([before, gap, after]), out)
    print(f"\nSaved {out.relative_to(ROOT)}  (left: original, right: masked)")


if __name__ == "__main__":
    main()
