"""Scores for comparing a predicted label map with the true (hand-checked) labels.

Everything comes from one table, the CONFUSION MATRIX:
  cm[t, p] = number of pixels whose truth is class t and prediction is class p.
The diagonal (t == p) is what's right; everything off the diagonal is a mistake.

Per class c:
  TP (true positives)  = cm[c, c]        said c, and it is c
  FP (false positives) = column c - TP   said c, but it isn't  (false alarms)
  FN (false negatives) = row c - TP      is c, but missed

  precision = TP / (TP + FP)   of what we CALLED c, how much really is c?
  recall    = TP / (TP + FN)   of what really IS c, how much did we find?
  F1        = 2 TP / (2 TP + FP + FN)   balances the two; high only if both are good
  IoU       = TP / (TP + FP + FN)       overlap / union; stricter than F1

Pixels whose truth is 0 ("unlabelled": no satellite data) are left out of every score.
"""

import numpy as np

CLASS_NAMES = {1: "water", 2: "sand / bare soil", 3: "built-up", 4: "other"}
IGNORE = 0
N_CLASSES = 5  # codes 0..4

# Coarser ways to score, by joining classes. Used when a class wasn't drawn the same way by
# everyone (e.g. "built-up" drawn as whole neighbourhoods vs just roofs): joining it with
# "other" stops that definition gap counting as mistakes. Codes -> new class name.
GROUPINGS = {
    "water_vs_rest": {"water": [1], "not water": [2, 3, 4]},
    "land_merged": {"water": [1], "sand / bare soil": [2], "land (built-up + other)": [3, 4]},
}


def confusion_matrix(truth: np.ndarray, pred: np.ndarray) -> np.ndarray:
    """(5, 5) table of pixel counts, rows = truth, columns = prediction. Ignores truth 0."""
    keep = truth != IGNORE
    t, p = truth[keep].astype(np.int64), pred[keep].astype(np.int64)
    # Trick: each (t, p) pair gets one number t*5 + p; counting those numbers fills the table.
    return np.bincount(t * N_CLASSES + p, minlength=N_CLASSES ** 2).reshape(N_CLASSES,
                                                                            N_CLASSES)


def merge(cm: np.ndarray, groups: dict[str, list[int]]) -> tuple[np.ndarray, dict]:
    """Join classes: add up their rows and columns. Returns the smaller matrix (code 0 still
    'ignore') and its class names, ready for scores(cm, names)."""
    old_to_new = np.zeros(N_CLASSES, int)  # code 0 stays 0
    for new, codes in enumerate(groups.values(), 1):
        old_to_new[codes] = new
    n = len(groups) + 1
    out = np.zeros((n, n), cm.dtype)
    np.add.at(out, (old_to_new[:, None], old_to_new[None, :]), cm)
    return out, dict(enumerate(groups, 1))


def scores(cm: np.ndarray, names: dict = CLASS_NAMES) -> dict:
    """Per-class precision, recall, F1, IoU, plus their averages and overall accuracy.
    Code 0 (row/column 0) is ignored."""
    cm = cm.copy()
    cm[0, :] = 0  # truth "unlabelled": not scored
    out = {}
    with np.errstate(divide="ignore", invalid="ignore"):  # a class never seen -> NaN
        for c, name in names.items():
            tp = cm[c, c]
            fp = cm[:, c].sum() - tp
            fn = cm[c, :].sum() - tp
            out[name] = {
                "precision": tp / (tp + fp),
                "recall": tp / (tp + fn),
                "f1": 2 * tp / (2 * tp + fp + fn),
                "iou": tp / (tp + fp + fn),
                "pixels": int(cm[c, :].sum()),  # how many truth pixels of this class
            }
    # Mean over classes: every class counts the same, however rare. Accuracy (share of all
    # pixels right) would let a big easy class like "other" hide a bad rare class.
    out["mean_iou"] = float(np.nanmean([out[n]["iou"] for n in names.values()]))
    out["mean_f1"] = float(np.nanmean([out[n]["f1"] for n in names.values()]))
    out["accuracy"] = float(np.trace(cm) / cm.sum())
    return out


def report(s: dict, names: dict = CLASS_NAMES) -> str:
    """Scores as a small text table."""
    w = max(18, *(len(n) + 2 for n in names.values()))
    lines = [f"{'class':<{w}}{'precision':>10}{'recall':>8}{'F1':>7}{'IoU':>7}{'pixels':>9}"]
    for name in names.values():
        r = s[name]
        lines.append(f"{name:<{w}}{r['precision']:>10.2f}{r['recall']:>8.2f}{r['f1']:>7.2f}"
                     f"{r['iou']:>7.2f}{r['pixels']:>9}")
    lines.append(f"mean IoU {s['mean_iou']:.3f}   mean F1 {s['mean_f1']:.3f}   "
                 f"pixel accuracy {s['accuracy']:.3f}")
    return "\n".join(lines)
