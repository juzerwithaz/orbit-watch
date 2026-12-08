import numpy as np
import pytest

from models.dataset import band_stats, pick_val_locations

LOCS = [f"{lake}_r{r}_c{c}" for lake in ("lakea", "lakeb") for r in range(4) for c in range(5)]


def test_val_places_are_per_lake_and_repeatable():
    val = pick_val_locations(LOCS * 2, 0.15, seed=42)  # *2: each place appears for 2 months
    assert sum(v.startswith("lakea") for v in val) == 3  # 15 % of 20 places
    assert sum(v.startswith("lakeb") for v in val) == 3
    assert val == pick_val_locations(LOCS * 2, 0.15, seed=42)  # same seed, same choice


def test_band_stats_ignore_no_data():
    X = np.ones((2, 6, 4, 4), np.float32)
    X[:, 0] = [[[1.0]], [[3.0]]]   # band 0: half the squares 1, half 3
    X[0, 1, 0, 0] = np.nan         # one missing pixel must not spoil band 1
    mean, std = band_stats(X)
    assert mean[0] == pytest.approx(2.0) and std[0] == pytest.approx(1.0)
    assert mean[1] == pytest.approx(1.0) and std[1] == pytest.approx(0.0)
