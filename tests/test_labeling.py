import geopandas as gpd
import numpy as np
from rasterio.transform import from_origin
from shapely.geometry import box

from labeling.progress import set_status
from labeling.rasterize_labels import OTHER, UNLABELLED, burn
from labeling.select_patches import bucket

# A 4 x 4 pixel square of 10 m pixels, top-left corner at (0, 40) in map metres.
T = from_origin(0, 40, 10, 10)
NO_NODATA = np.zeros((4, 4), bool)


def test_undrawn_pixels_are_other():
    empty = gpd.GeoDataFrame({"class": []}, geometry=[])
    assert (burn(empty, T, 4, NO_NODATA) == OTHER).all()


def test_shape_fills_pixels_whose_centre_is_inside():
    water = gpd.GeoDataFrame({"class": [1]}, geometry=[box(0, 20, 20, 40)])  # top-left 2x2
    labels = burn(water, T, 4, NO_NODATA)
    assert (labels[:2, :2] == 1).all()
    assert (labels == 1).sum() == 4


def test_last_drawn_shape_wins():
    # pre-filled water over the whole square, then a built-up shape drawn on top
    shapes = gpd.GeoDataFrame({"class": [1, 3]},
                              geometry=[box(0, 0, 40, 40), box(0, 30, 10, 40)])
    labels = burn(shapes, T, 4, NO_NODATA)
    assert labels[0, 0] == 3 and labels[3, 3] == 1


def test_self_crossing_shape_is_repaired():
    from shapely.geometry import Polygon
    # A "bow-tie": corners clicked out of order, so the outline crosses itself.
    bowtie = Polygon([(0, 40), (40, 0), (40, 40), (0, 0)])
    assert not bowtie.is_valid
    labels = burn(gpd.GeoDataFrame({"class": [1]}, geometry=[bowtie]), T, 4, NO_NODATA)
    assert (labels == 1).sum() > 0  # still burned in, not silently dropped


def test_no_satellite_data_is_unlabelled():
    nodata = NO_NODATA.copy()
    nodata[3, 3] = True
    empty = gpd.GeoDataFrame({"class": []}, geometry=[])
    assert burn(empty, T, 4, nodata)[3, 3] == UNLABELLED


def test_progress_marks_and_reports_unknown_ids():
    queue = [{"patch_id": "a", "status": "todo"}, {"patch_id": "b", "status": "todo"}]
    assert set_status(queue, ["a", "zzz"], "done") == ["zzz"]
    assert [q["status"] for q in queue] == ["done", "todo"]


def test_water_buckets():
    assert [bucket(0.0), bucket(0.2), bucket(0.7)] == ["no_water", "some_water", "mostly_water"]


def _bands(green, red, nir, swir):
    """(6, 1, 1) reflectance stack: B02 B03 B04 B08 B11 B12."""
    return np.array([0.05, green, red, nir, swir, swir], float).reshape(6, 1, 1)


AUTO = {"water_mndwi": 0.0, "worldcover_builtup": 50, "bare_max_ndvi": 0.25,
        "bare_min_red": 0.08, "min_bare_pixels": 1}


def test_auto_label_rules_in_order():
    from labeling.auto_labels import BARE, BUILT, OTHER, WATER, auto_label
    water = _bands(green=0.08, red=0.05, nir=0.03, swir=0.02)
    sand = _bands(green=0.15, red=0.18, nir=0.22, swir=0.30)
    plants = _bands(green=0.08, red=0.04, nir=0.35, swir=0.18)
    wc_field, wc_town = np.array([[40]]), np.array([[50]])
    assert auto_label(water, wc_town, AUTO)[0, 0] == WATER   # this month's water beats the 2021 map
    assert auto_label(sand, wc_town, AUTO)[0, 0] == BUILT    # bright roofs are not sand
    assert auto_label(sand, wc_field, AUTO)[0, 0] == BARE
    assert auto_label(plants, wc_field, AUTO)[0, 0] == OTHER


def test_small_blobs_are_dropped():
    from labeling.auto_labels import drop_small
    m = np.zeros((6, 6), bool)
    m[0, 0] = True          # lone pixel
    m[3:6, 3:6] = True      # 9-pixel blob
    kept = drop_small(m, 5)
    assert not kept[0, 0] and kept[3:6, 3:6].all()


def test_other_painted_over_wrong_sand():
    # auto sand everywhere, then a hand-drawn "4 other" over the top-left 2x2
    shapes = gpd.GeoDataFrame({"class": [2, 4]}, geometry=[box(0, 0, 40, 40), box(0, 20, 20, 40)])
    labels = burn(shapes, T, 4, NO_NODATA)
    assert (labels[:2, :2] == OTHER).all() and labels[3, 3] == 2


def test_shape_without_class_is_skipped():
    shapes = gpd.GeoDataFrame({"class": [1, None]}, geometry=[box(0, 0, 40, 40), box(0, 20, 20, 40)])
    labels = burn(shapes, T, 4, NO_NODATA)
    assert (labels == 1).all()


def test_scratch_pick_follows_mix_and_is_repeatable():
    from labeling.prepare_scratch import pick
    places = {f"p{i}": k for i, k in enumerate(["some_water"] * 5 + ["no_water"] * 5 + ["mostly_water"] * 2)}
    chosen = pick(places, {"some_water": 3, "no_water": 2, "mostly_water": 1}, seed=1)
    kinds = [places[c] for c in chosen]
    assert kinds.count("some_water") == 3 and kinds.count("no_water") == 2 and len(set(chosen)) == 6
    assert chosen == pick(places, {"some_water": 3, "no_water": 2, "mostly_water": 1}, seed=1)
