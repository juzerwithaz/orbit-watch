"""Score a set of predicted label maps against the hand-checked labels.

Truth:       data/labels/masks/<patch_id>.tif   (squares marked "done" in labels/queue.csv)
Prediction:  <pred_dir>/<patch_id>.tif          (same grid, same class codes 1-4)

Pixel counts from every square are added into ONE confusion matrix, then scored. (Averaging
per-square scores instead would let a square with 10 water pixels count as much as one with
10,000.) Results also go to data/eval/<name>.json for the write-up.

Run:  uv run python -m models.evaluate --pred-dir data/labels/auto --name rules
"""

import argparse
import csv
import json

import numpy as np
import rasterio

from labeling.prepare_labels import LABELS_DIR
from models.metrics import CLASS_NAMES, N_CLASSES, confusion_matrix, report, scores
from pipeline.config import ROOT


def evaluate(pred_dir, split: str = "test") -> tuple[np.ndarray, dict]:
    """Summed confusion matrix over all checked squares of a split, and one per month."""
    with open(LABELS_DIR / "queue.csv") as f:
        squares = [q for q in csv.DictReader(f) if q["status"] == "done" and q["split"] == split]
    total = np.zeros((N_CLASSES, N_CLASSES), np.int64)
    by_month = {}
    for q in squares:
        with rasterio.open(ROOT / "data" / "labels" / "masks" / f"{q['patch_id']}.tif") as t, \
                rasterio.open(pred_dir / f"{q['patch_id']}.tif") as p:
            cm = confusion_matrix(t.read(1), p.read(1))
        total += cm
        by_month[q["month"]] = by_month.get(q["month"], 0) + cm
    return total, by_month, len(squares)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pred-dir", required=True, help="folder of predicted label GeoTIFFs")
    parser.add_argument("--name", required=True, help="short name for this result, e.g. rules")
    parser.add_argument("--split", default="test", choices=["train", "test"])
    args = parser.parse_args()

    cm, by_month, n = evaluate(ROOT / args.pred_dir, args.split)
    s = scores(cm)
    print(f"{args.name} on {n} {args.split} squares\n{report(s)}")
    for month, mcm in sorted(by_month.items()):
        ms = scores(mcm)
        print(f"  {month}: mean IoU {ms['mean_iou']:.3f}   " +
              "  ".join(f"{name} {ms[name]['iou']:.2f}" for name in CLASS_NAMES.values()))

    out = ROOT / "data" / "eval" / f"{args.name}_{args.split}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"name": args.name, "split": args.split, "squares": n,
                               "scores": s, "confusion_matrix": cm.tolist(),
                               "by_month": {m: scores(c) for m, c in by_month.items()}},
                              indent=2, default=float))
    print(f"Saved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
