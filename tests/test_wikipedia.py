import pytest

from server import wikipedia
from server.wikipedia import km_between, pick, query_for, tidy

BELLANDUR_BOX = [77.64, 12.91, 77.69, 12.95]


def page(index, title, lon, lat, extract="Some text."):
    return {"index": index, "title": title, "extract": extract,
            "fullurl": f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}",
            "coordinates": [{"lon": lon, "lat": lat}] if lon is not None else None}


def test_query_adds_lake_only_when_the_name_has_no_water_word():
    assert query_for("puzhal_lake") == "puzhal lake"
    assert query_for("chembarambakkam") == "chembarambakkam lake"
    assert query_for("hussain-sagar") == "hussain sagar"


def test_distance():
    # Lake Mead: our box centre to Wikipedia's point, about 39 km
    assert km_between(-114.767, 36.075, -114.39, 36.25) == pytest.approx(39, abs=1)


def test_the_suburb_with_the_same_name_is_skipped():
    pages = [page(1, "Bellandur", 77.676, 12.926),            # first, near, but not water
             page(2, "Bellandur Lake", 77.663, 12.934, "Bellandur Lake is located ...")]
    assert pick(pages, BELLANDUR_BOX, 50) == {
        "title": "Bellandur Lake", "extract": "Bellandur Lake is located ...",
        "url": "https://en.wikipedia.org/wiki/Bellandur_Lake"}


def test_a_lake_far_away_or_without_a_point_is_skipped():
    pages = [page(1, "Lake Powell", -111.48, 36.94),          # another state
             page(2, "List of lakes of India", None, None)]  # no map point
    assert pick(pages, BELLANDUR_BOX, 50) is None


def test_tidy_drops_pronunciation_and_empty_brackets():
    assert tidy("Vihar Lake (Pronunciation: [ʋiɦaːɾ]) is located near Vihar.") == \
        "Vihar Lake is located near Vihar."
    assert tidy("Puzhal Lake ( ) is a lake (a big one).") == "Puzhal Lake is a lake (a big one)."


def test_background_asks_once_and_remembers(monkeypatch):
    wikipedia.background.cache_clear()
    calls = []
    reply = {"query": {"pages": [page(1, "Bellandur Lake", 77.663, 12.934)]}}
    monkeypatch.setattr(wikipedia, "_fetch", lambda url, ua: calls.append(url) or reply)
    for _ in range(2):
        found = wikipedia.background("bellandur", tuple(BELLANDUR_BOX), "http://wiki.test",
                                     "test", 4, 50)
    assert found["title"] == "Bellandur Lake" and len(calls) == 1
    assert "gsrsearch=bellandur+lake" in calls[0]
