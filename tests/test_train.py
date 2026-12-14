import numpy as np
import pytest

# The U-Net needs PyTorch (~2.5 GB). The GitHub test run skips it to stay fast;
# on a laptop with the "ml" group installed these tests run as normal.
torch = pytest.importorskip("torch")

from models.train import IGNORE, augment, class_weights, normalise, to_targets


def test_label_codes_become_channels_and_no_data_is_ignored():
    assert to_targets(np.array([0, 1, 2, 3, 4])).tolist() == [IGNORE, 0, 1, 2, 3]


def test_normalise_scales_bands_and_fills_no_data():
    X = np.full((1, 2, 2, 2), 3.0, np.float32)
    X[0, 1, 0, 0] = np.nan
    out = normalise(X, mean=[1.0, 3.0], std=[2.0, 1.0])
    assert out[0, 0, 0, 0] == 1.0      # (3 - 1) / 2
    assert out[0, 1, 0, 0] == 0.0      # no data -> 0 ("an average pixel")


def test_augment_moves_image_and_labels_together():
    x = torch.arange(16.0).reshape(1, 1, 4, 4)
    y = torch.arange(16).reshape(1, 4, 4)
    for _ in range(10):
        xa, ya = augment(x, y)
        assert torch.equal(xa[:, 0].long(), ya)  # every pixel keeps its own label


def test_rare_classes_get_more_weight():
    t = np.array([0] * 90 + [1] * 10)
    w = class_weights(t, 2)
    assert w[1] > w[0] and np.isclose(w.mean(), 1)
