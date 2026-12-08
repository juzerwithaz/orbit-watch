import pytest

from pipeline.config import utm_crs
from pipeline.process_lake import box_area_km2, check_request


def box(west, south, east, north):
    return {"type": "Polygon", "coordinates": [[[west, south], [east, south], [east, north],
                                                [west, north], [west, south]]]}


def test_utm_zone_follows_the_lake():
    assert utm_crs(box(80.1, 13.0, 80.2, 13.1)) == "EPSG:32644"   # Chennai
    assert utm_crs(box(77.6, 12.9, 77.7, 13.0)) == "EPSG:32643"   # Bengaluru, next zone west
    assert utm_crs(box(-58.5, -34.7, -58.3, -34.5)) == "EPSG:32721"  # Buenos Aires: south


def test_box_area():
    # 0.1 x 0.1 degrees at the equator is about 11 x 11 km
    assert box_area_km2(0, 0, 0.1, 0.1) == pytest.approx(124, rel=0.01)


@pytest.mark.parametrize("name, bbox, before, after, message", [
    ("Bad Name", None, ["2019"], ["2023"], "name"),
    ("lake", [77.7, 12.9, 77.6, 13.0], ["2019"], ["2023"], "west < east"),
    ("lake", [77.0, 12.0, 78.0, 13.0], ["2019"], ["2023"], "limit"),
    ("lake", None, ["2017"], ["2023"], "2019 or later"),
    ("lake", None, ["2023"], ["2020"], "before"),
])
def test_bad_requests_are_refused(name, bbox, before, after, message):
    with pytest.raises(ValueError, match=message):
        check_request(name, bbox, before, after, max_area_km2=400)


def test_good_request_passes():
    check_request("bellandur", [77.64, 12.91, 77.69, 12.95], ["2019", "2020"], ["2023", "2024"], 400)
