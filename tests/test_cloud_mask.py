import numpy as np

from pipeline.cloud_mask import invalid_mask, valid_fraction

MASKED = [0, 1, 3, 8, 9, 10]


def test_masks_cloud_classes_only():
    scl = np.array([[4, 5, 6], [7, 8, 9]], dtype=np.uint8)
    mask = invalid_mask(scl, MASKED, buffer_px=0)
    # vegetation, soil, water, unclassified stay; clouds 8 and 9 are masked
    assert mask.tolist() == [[False, False, False], [False, True, True]]


def test_unclassified_shoreline_is_kept():
    # Class 7 traces the lake shoreline in our area: it must never be masked.
    scl = np.full((3, 3), 7, dtype=np.uint8)
    assert not invalid_mask(scl, MASKED, buffer_px=2).any()


def test_buffer_grows_mask():
    scl = np.full((5, 5), 4, dtype=np.uint8)
    scl[2, 2] = 9  # one cloud pixel in the middle
    mask = invalid_mask(scl, MASKED, buffer_px=1)
    # One step of dilation with scipy's default shape (a "+" cross) adds the 4 direct
    # neighbours, not the diagonals: 1 + 4 = 5 pixels.
    assert mask.sum() == 5
    assert mask[1, 2] and mask[2, 1] and not mask[1, 1]


def test_valid_fraction():
    invalid = np.array([[True, False], [False, False]])
    assert valid_fraction(invalid) == 0.75
