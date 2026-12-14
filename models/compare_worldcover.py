"""Check our water map against an independent one: ESA WorldCover 2020.

WorldCover is made by a different team with a different method (machine learning on Sentinel-1
radar and Sentinel-2 images), at the same 10 m. Its class 80, "permanent water bodies", means
water most of the year. Ours, for the same year: water in at least `often` (75 %) of 2020's clear
months (MNDWI > 0). Same year, same pixel grid, so any difference is in the two methods.

What it checks: that our "usually water" is right, the building block of every change class.
What it can't check: change itself. WorldCover exists only for 2020 and 2021, and JRC Global
Surface Water (on Planetary Computer) stops at 2020, so neither covers our 2023-2024 period.

Scores (pixels we could see in 2020 only):
  agree (IoU)   water in both / water in either
  we find       of WorldCover's water, how much we also call water   (recall)
  they confirm  of our water, how much WorldCover also calls water    (precision)

Run:  uv run python -m models.compare_worldcover [--lakes lake_mead puzhal_lake ...]
"""

import argparse

import numpy as np

from pipeline.change import load_period, water_frequency
from pipeline.config import lake_dir, load_settings
from pipeline.worldcover import load_worldcover

WATER = 80  # WorldCover "permanent water bodies"
LAKES = ["lake_mead", "chembarambakkam", "bellandur", "puzhal_lake", "vihar_lake",
         "lake_nakuru", "lake_bumbunga"]


def agreement(ours: np.ndarray, theirs: np.ndarray, seen: np.ndarray) -> dict:
    """ours, theirs: True = water; seen: True where both maps have an answer."""
    ours, theirs = ours & seen, theirs & seen
    both, either = (ours & theirs).sum(), (ours | theirs).sum()
    return {"iou": both / either if either else float("nan"),
            "we_find": both / theirs.sum() if theirs.sum() else float("nan"),
            "they_confirm": both / ours.sum() if ours.sum() else float("nan"),
            "ours_ha": ours.sum() / 100, "theirs_ha": theirs.sum() / 100}


def compare_lake(settings: dict, lake: str, year: str = "2020") -> dict:
    cfg = settings["change"]
    water, clear, used, _ = load_period(lake_dir(settings, "composite", lake), [year],
                                        settings["baseline"]["fixed_threshold"],
                                        cfg.get("dark_floor", 0.0))
    freq = water_frequency(water, clear, cfg["min_clear_months"])
    with np.errstate(invalid="ignore"):
        ours = freq >= cfg["often"]
    theirs = load_worldcover(settings, lake, year) == WATER
    return agreement(ours, theirs, np.isfinite(freq)) | {"months": len(used)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lakes", nargs="+", default=LAKES)
    args = parser.parse_args()
    settings = load_settings()
    print("| Lake | Our water | WorldCover water | Agree (IoU) | We find | They confirm |")
    print("|---|---|---|---|---|---|")
    for lake in args.lakes:
        s = compare_lake(settings, lake)
        print(f"| {lake} | {s['ours_ha']:,.0f} ha | {s['theirs_ha']:,.0f} ha | {s['iou']:.2f} "
              f"| {s['we_find']:.0%} | {s['they_confirm']:.0%} |", flush=True)


if __name__ == "__main__":
    main()
