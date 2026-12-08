"""Package the squares into three files the model trains and is scored on.

  train.npz  training lakes, minus the validation places. Labels: automatic (weak), except
             squares checked by hand, which use the hand labels.
  val.npz    ~15 % of training-lake PLACES, both months together. Same kind of labels.
             Watched during training to see if the model is learning or just memorising.
  test.npz   the test lake (Puzhal), hand-checked labels only. Never seen in training.

Each file holds X (squares, 6 bands, 128, 128) reflectance, Y (squares, 128, 128) class
codes, and the patch ids. norm.json holds each band's mean and spread (std) from the
TRAINING set only, used to put all bands on a similar scale before the network sees them.

Run:  uv run python -m models.dataset
"""

import csv
import json

import numpy as np
import rasterio

from pipeline.composites import REFLECTANCE_BANDS
from pipeline.config import ROOT, load_settings


def pick_val_locations(locations: list[str], fraction: float, seed: int) -> set[str]:
    """Choose validation places per lake. A place's two months always go to the same side,
    otherwise the model could be checked on a place it trained on (in another month)."""
    rng = np.random.default_rng(seed)
    by_lake = {}
    for loc in sorted(set(locations)):
        by_lake.setdefault(loc.rsplit("_r", 1)[0], []).append(loc)
    chosen = set()
    for lake, locs in sorted(by_lake.items()):
        n = max(1, round(len(locs) * fraction))
        chosen |= set(rng.choice(locs, size=n, replace=False))
    return chosen


def band_stats(X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Mean and std of each band over all squares and pixels, ignoring NaN (no data)."""
    return np.nanmean(X, axis=(0, 2, 3)), np.nanstd(X, axis=(0, 2, 3))


def read(path) -> np.ndarray:
    with rasterio.open(path) as src:
        return src.read()


def main() -> None:
    settings = load_settings()
    cfg = settings["model"]
    out_dir = ROOT / cfg["out_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(ROOT / settings["patches"]["out_dir"] / "index.csv") as f:
        patches = [p for p in csv.DictReader(f) if p["exported"] == "True"]
    with open(ROOT / "labels" / "queue.csv") as f:
        hand = {q["patch_id"] for q in csv.DictReader(f) if q["status"] == "done"}

    train_locs = [p["location_id"] for p in patches if p["split"] == "train"]
    val_locs = pick_val_locations(train_locs, cfg["val_fraction"], cfg["seed"])

    sets = {"train": [], "val": [], "test": []}
    for p in patches:
        if p["split"] == "test":
            if p["patch_id"] in hand:  # only hand-checked squares can score the model
                sets["test"].append(p)
        else:
            sets["val" if p["location_id"] in val_locs else "train"].append(p)

    masks, auto = ROOT / "data" / "labels" / "masks", ROOT / settings["auto_labels"]["out_dir"]
    packed = {}
    for name, items in sets.items():
        X = np.stack([read(ROOT / settings["patches"]["out_dir"] / p["split"] / p["lake"] /
                           f"{p['patch_id']}.tif") for p in items]).astype(np.float32)
        # Hand labels beat automatic ones wherever we have them.
        Y = np.stack([read((masks if p["patch_id"] in hand else auto) /
                           f"{p['patch_id']}.tif")[0] for p in items]).astype(np.uint8)
        ids = np.array([p["patch_id"] for p in items])
        packed[name] = (X, Y, ids)
        n_hand = sum(p["patch_id"] in hand for p in items)
        shares = np.bincount(Y.ravel(), minlength=5) / Y.size
        print(f"{name:<6}{len(items):>4} squares ({n_hand} hand-labelled)  "
              f"unlabelled {shares[0]:.0%}  water {shares[1]:.0%}  sand {shares[2]:.0%}  "
              f"built-up {shares[3]:.0%}  other {shares[4]:.0%}")

    # Normalisation numbers come from TRAIN only: val and test must look like data the
    # model has never seen, including when choosing the scale.
    mean, std = band_stats(packed["train"][0])
    for name, (X, Y, ids) in packed.items():
        np.savez_compressed(out_dir / f"{name}.npz", X=X, Y=Y, ids=ids)
    (out_dir / "norm.json").write_text(json.dumps(
        {"bands": REFLECTANCE_BANDS, "mean": mean.tolist(), "std": std.tolist()}, indent=2))
    print("band   mean    std")
    for b, m, s in zip(REFLECTANCE_BANDS, mean, std):
        print(f"{b:<5}{m:>6.3f}{s:>7.3f}")
    print(f"Saved train/val/test.npz + norm.json in {out_dir.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
