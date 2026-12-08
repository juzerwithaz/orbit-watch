import numpy as np
import pytest

from models.metrics import confusion_matrix, scores

# 7 pixels, small enough to check by hand:
#   truth: water x4, sand x2, unlabelled x1
#   pred : 3 water right, 1 water missed (called other), 1 sand called water, 1 sand right,
#          and the unlabelled pixel (predicted built-up) must be ignored.
TRUTH = np.array([1, 1, 1, 1, 2, 2, 0])
PRED = np.array([1, 1, 1, 4, 1, 2, 3])


def test_confusion_matrix_counts_and_ignores_unlabelled():
    cm = confusion_matrix(TRUTH, PRED)
    assert cm.sum() == 6            # the unlabelled pixel is not counted
    assert cm[1, 1] == 3 and cm[1, 4] == 1 and cm[2, 1] == 1 and cm[2, 2] == 1
    assert cm[:, 3].sum() == 0      # the ignored built-up guess left no trace


def test_scores_match_hand_calculation():
    s = scores(confusion_matrix(TRUTH, PRED))
    water = s["water"]   # TP 3, FP 1, FN 1
    assert water["precision"] == pytest.approx(0.75)
    assert water["recall"] == pytest.approx(0.75)
    assert water["f1"] == pytest.approx(0.75)
    assert water["iou"] == pytest.approx(3 / 5)
    sand = s["sand / bare soil"]  # TP 1, FP 0, FN 1
    assert sand["precision"] == 1 and sand["recall"] == 0.5 and sand["iou"] == 0.5
    assert np.isnan(s["built-up"]["iou"])  # never in truth, never predicted: no score
    assert s["other"]["iou"] == 0          # predicted once, wrongly
    assert s["mean_iou"] == pytest.approx((0.6 + 0.5 + 0) / 3)
    assert s["accuracy"] == pytest.approx(4 / 6)


def test_perfect_prediction():
    s = scores(confusion_matrix(TRUTH, TRUTH))
    assert s["mean_iou"] == 1 and s["accuracy"] == 1


def test_merge_joins_rows_and_columns():
    from models.metrics import merge
    cm = np.zeros((5, 5), int)
    cm[3, 4] = 10   # truth built-up, predicted other: a mistake with 4 classes...
    cm[1, 1] = 5
    merged, names = merge(cm, {"water": [1], "land": [2, 3, 4]})
    assert names == {1: "water", 2: "land"}
    assert merged[2, 2] == 10 and merged[1, 1] == 5  # ...but right once they're joined
    s = scores(merged, names)
    assert s["land"]["iou"] == 1.0 and s["accuracy"] == 1.0
