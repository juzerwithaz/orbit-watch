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
