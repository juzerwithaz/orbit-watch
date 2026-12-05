import numpy as np
import pytest

from pipeline.indices import mndwi


def test_water_is_positive_land_is_negative():
    green = np.array([0.08, 0.08])
    swir = np.array([0.01, 0.25])  # water absorbs SWIR, soil reflects it
    water, land = mndwi(green, swir)
    assert water == pytest.approx((0.08 - 0.01) / 0.09)
    assert water > 0 > land


def test_no_data_gives_nan_without_crashing():
    assert np.isnan(mndwi(np.array([0.0, np.nan]), np.array([0.0, 0.1]))).all()
