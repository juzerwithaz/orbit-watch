import numpy as np

from pipeline.change import (DRIER, LOST, NEW, NO_CHANGE, NODATA, PERMANENT, WETTER, classify_change,
                             monthly_water, no_signal, water_frequency)


def test_monthly_water_counts_hectares_skips_roofs_and_reports_seen_share():
    # 2 months on a 100 x 100 px box (100 ha); 50 px of row 0 are a roof.
    # Month 1: 300 water px, all seen. Month 2: bottom 20 % cloudy, 100 water px in row 0.
    water = np.zeros((2, 100, 100), bool)
    clear = np.ones((2, 100, 100), bool)
    water[0, :3] = True
    water[1, 0] = True
    clear[1, 80:] = False
    roofs = np.zeros((100, 100), bool)
    roofs[0, :50] = True
    out = monthly_water(water, clear, ["2019-01", "2019-02"], roofs)
    # 300 - 50 roof px = 250 px = 2.5 ha;  100 - 50 = 50 px = 0.5 ha
    assert out == [{"month": "2019-01", "water_ha": 2.5, "seen": 1.0},
                   {"month": "2019-02", "water_ha": 0.5, "seen": 0.8}]
    # The cloud only covers dry land outside the lake area (top half): month 2 is fully seen.
    lake_area = np.zeros((100, 100), bool)
    lake_area[:50] = True
    out = monthly_water(water, clear, ["2019-01", "2019-02"], roofs, lake_area)
    assert out[1]["seen"] == 1.0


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


def test_roofs_hide_new_and_permanent_water_but_never_lost_water():
    before = np.zeros((10, 10), np.float32)
    after = before.copy()
    after[0:3, 0:5] = 1.0                        # 15 px "new water"...
    builtup = np.zeros((10, 10), bool)
    builtup[0:3, 0:5] = True                     # ...on roofs: ignored
    before[5:8, 0:5], after[5:8, 0:5] = 1, 1     # "permanent water" on roofs: ignored
    builtup[5:8, 0:5] = True
    before[5:8, 6:10] = 1.0                      # 12 px water now built on: LOST, kept
    builtup[5:8, 6:10] = True
    out = classify_change(before, after, 0.75, 0.25, min_pixels=10, builtup=builtup)
    assert (out[0:3, 0:5] == NO_CHANGE).all() and (out[5:8, 0:5] == NO_CHANGE).all()
    assert (out[5:8, 6:10] == LOST).all()


def test_roof_edge_leftover_is_dropped_as_a_speck():
    before = np.zeros((10, 10), np.float32)
    after = before.copy()
    after[0:3, 0:5] = 1.0                        # 15 px new water
    builtup = np.zeros((10, 10), bool)
    builtup[0:3, 0:4] = True                     # roof covers 12 px: 3 px left, a speck
    out = classify_change(before, after, 0.75, 0.25, min_pixels=10, builtup=builtup)
    assert not (out == NEW).any()


def test_wetter_and_drier_catch_partial_change():
    before = np.zeros((10, 10), np.float32)
    after = before.copy()
    after[0:3, 0:5] = 0.5                         # 0 % -> 50 %: a new, often weedy pond
    before[5:8, 0:5], after[5:8, 0:5] = 0.9, 0.5  # 90 % -> 50 %: holds water less often
    before[5:8, 6:10], after[5:8, 6:10] = 0.3, 0.5  # +20 points: below the 30-point shift
    out = classify_change(before, after, 0.75, 0.25, min_pixels=10, shift=0.3)
    assert (out[0:3, 0:5] == WETTER).all()
    assert (out[5:8, 0:5] == DRIER).all()
    assert (out[5:8, 6:10] == NO_CHANGE).all()


def test_stronger_labels_win_over_wetter_and_drier():
    before = np.zeros((10, 10), np.float32)
    after = before.copy()
    after[0:3, 0:5] = 1.0                         # 0 -> 100 %: NEW, not just wetter
    before[5:8, 0:5] = 1.0                        # 100 -> 0 %: LOST, not just drier
    out = classify_change(before, after, 0.75, 0.25, min_pixels=10, shift=0.3)
    assert (out[0:3, 0:5] == NEW).all() and (out[5:8, 0:5] == LOST).all()


def test_wetter_ignored_on_roofs_but_drier_kept():
    before = np.zeros((10, 10), np.float32)
    after = before.copy()
    after[0:3, 0:5] = 0.5                         # "wetter" roof
    before[5:8, 0:5], after[5:8, 0:5] = 0.6, 0.2  # water shrinking into buildings
    roofs = np.zeros((10, 10), bool)
    roofs[0:3, 0:5] = roofs[5:8, 0:5] = True
    out = classify_change(before, after, 0.75, 0.25, min_pixels=10, builtup=roofs, shift=0.3)
    assert (out[0:3, 0:5] == NO_CHANGE).all() and (out[5:8, 0:5] == DRIER).all()


def test_floor_dark_pixels_are_unknown_not_dry():
    # Winter water in pre-2022 images: green cut off at 0.0001 (SWIR may sit just above it).
    green = np.array([0.0001, 0.0001, 0.0063, 0.20])
    #                 deep     near shore  dark water (2024)  land
    assert no_signal(green, floor=0.001).tolist() == [True, True, False, False]


def test_mostly_water_in_both_periods_is_permanent_not_a_hole():
    before = np.zeros((10, 10), np.float32)
    after = before.copy()
    before[0:3, 0:5], after[0:3, 0:5] = 0.73, 1.0   # +27 points: was a hole, now permanent
    before[5:8, 0:5], after[5:8, 0:5] = 0.57, 1.0   # +43 points: still a real rise -> wetter
    before[5:8, 6:10], after[5:8, 6:10] = 0.6, 0.6  # never "usually" water: stays no change
    before[0:3, 6:10], after[0:3, 6:10] = 0.9, 0.7  # -20 points, mostly water: permanent
    roofs = np.zeros((10, 10), bool)
    roofs[0:3, 6:10] = True                          # ...unless it's a roof
    out = classify_change(before, after, 0.75, 0.25, min_pixels=10, builtup=roofs, shift=0.3,
                          mostly=0.5)
    assert (out[0:3, 0:5] == PERMANENT).all()
    assert (out[5:8, 0:5] == WETTER).all()
    assert (out[5:8, 6:10] == NO_CHANGE).all()
    assert (out[0:3, 6:10] == NO_CHANGE).all()
    # Off by default: the old behaviour.
    assert (classify_change(before, after, 0.75, 0.25, 10, shift=0.3)[0:3, 0:5] == NO_CHANGE).all()
