import numpy as np
import pytest

from models.mndwi_baseline import LAND, NODATA, WATER, area_km2, otsu_threshold, water_mask


def test_otsu_finds_the_gap_between_two_humps():
    rng = np.random.default_rng(0)
    land = rng.normal(-0.45, 0.08, 7000)   # big land hump
    water = rng.normal(0.45, 0.05, 3000)   # smaller water hump
    t = otsu_threshold(np.concatenate([land, water]))
    assert -0.15 < t < 0.15                # lands in the valley between them


def test_otsu_ignores_nan():
    values = np.array([-0.5] * 50 + [0.5] * 50 + [np.nan] * 1000)
    assert -0.5 < otsu_threshold(values) < 0.5


def test_water_mask_values():
    index = np.array([0.3, -0.2, np.nan, 0.0])
    # 0.0 is NOT above a threshold of 0, so it's land.
    assert water_mask(index, 0.0).tolist() == [WATER, LAND, NODATA, LAND]


def test_area_in_km2():
    mask = np.full((100, 100), WATER, dtype=np.uint8)  # 10,000 pixels of 10 m x 10 m
    assert area_km2(mask, WATER, pixel_m=10) == pytest.approx(1.0)
