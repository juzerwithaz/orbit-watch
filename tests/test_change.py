import numpy as np

from pipeline.change import (LOST, NEW, NO_CHANGE, NODATA, PERMANENT, classify_change,
                             water_frequency)


def test_frequency_counts_only_clear_months():
    # 4 months, one pixel: water, water, cloudy, land -> 2 of 3 clear months
    water = np.array([1, 1, 1, 0], bool).reshape(4, 1, 1)
    clear = np.array([1, 1, 0, 1], bool).reshape(4, 1, 1)
    assert water_frequency(water, clear, min_clear=3)[0, 0] == np.float32(2 / 3)


def test_frequency_too_few_clear_months_is_nan():
    water = np.ones((4, 1, 1), bool)
    clear = np.array([1, 0, 0, 0], bool).reshape(4, 1, 1)
    assert np.isnan(water_frequency(water, clear, min_clear=2)[0, 0])


def test_classify_change():
    before = np.full((10, 10), 0.0, np.float32)
    after = before.copy()
    before[0:4, 0:5] = 1.0                       # 20 px water that dried up -> lost
    before[5:8, 0:5], after[5:8, 0:5] = 0.9, 0.9  # always water -> permanent
    after[0:4, 6:10] = 0.8                       # 16 px new water
    before[9, 9] = 1.0                            # 1 px lost: a speck, dropped
    before[8, 0] = 0.5                            # seasonal before, dry after: not lasting
    before[9, 0] = np.nan                         # never seen clearly -> no data
    out = classify_change(before, after, often=0.75, rarely=0.25, min_pixels=10)
    assert (out[0:4, 0:5] == LOST).all() and (out[5:8, 0:5] == PERMANENT).all()
    assert (out[0:4, 6:10] == NEW).all()
    assert out[9, 9] == NO_CHANGE and out[8, 0] == NO_CHANGE and out[9, 0] == NODATA
