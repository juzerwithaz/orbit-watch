"""Background for a lake: the first sentences of its English Wikipedia article.

This is Wikipedia's text, not our measurement, and the web page labels it so (with the
article's link and licence, CC BY-SA 4.0). Our own numbers stay in the chart and the story.

Finding the right article (searching the lake's name alone is not enough):
  - the title must name a water body (lake, reservoir, dam ...): "Bellandur" is also a
    suburb next to Bellandur Lake, and "Puzhal" a town next to Puzhal Lake
  - its map point must be within `max_km` of our box's centre: a search for one lake also
    returns lakes hundreds of km away (Lake Mead -> Lake Powell). Not "inside the box": a big
    lake's point is its middle, which a box around one bay can miss (Lake Mead: ~39 km)
The first search result that passes both wins; none passing = no background shown.
"""

import json
import math
import re
import urllib.parse
import urllib.request
from functools import lru_cache

# Words that make a title a water body (aeri / eri: Tamil "lake"; sagar, jheel: Hindi).
WATER_WORDS = re.compile(r"\b(lake|lakes|reservoir|dam|tank|pond|lagoon|aeri|eri|sagar|"
                         r"jheel|wetland|marsh)\b", re.IGNORECASE)


class WikipediaError(Exception):
    """Wikipedia couldn't be reached or answered badly."""


def _fetch(url: str, user_agent: str) -> dict:
    try:
        request = urllib.request.Request(url, headers={"User-Agent": user_agent})
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response)
    except (OSError, ValueError) as e:  # network down, timeout, bad JSON
        raise WikipediaError(f"Wikipedia is unavailable right now ({e})") from e


def query_for(lake: str) -> str:
    """'puzhal_lake' -> 'puzhal lake'; 'chembarambakkam' -> 'chembarambakkam lake'."""
    words = lake.replace("_", " ").replace("-", " ").strip()
    return words if WATER_WORDS.search(words) else f"{words} lake"


def km_between(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Distance on the ground, close enough for 'is it within 50 km' (flat-earth formula:
    a degree of longitude shrinks with the cosine of the latitude)."""
    dx = (lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    return 111.2 * math.hypot(dx, lat2 - lat1)


# "(Pronunciation: [...])", "(pronounced ...)" and brackets left empty by the extract, e.g. "( )"
NOISE = re.compile(r"\s*\((?:[^()]*\b(?:pronunciation|pronounced|IPA)\b[^()]*|[\s;,]*)\)",
                   re.IGNORECASE)


def tidy(text: str) -> str:
    """Drop pronunciation guides and empty brackets: noise in a short summary."""
    return NOISE.sub("", text).strip()


def pick(pages: list[dict], bbox: list[float], max_km: float) -> dict | None:
    """The first search result (in Wikipedia's order) that is a nearby water body."""
    west, south, east, north = bbox
    lon, lat = (west + east) / 2, (south + north) / 2
    for page in sorted(pages, key=lambda p: p.get("index", 0)):
        point = (page.get("coordinates") or [None])[0]
        if (point and WATER_WORDS.search(page["title"]) and page.get("extract")
                and km_between(lon, lat, point["lon"], point["lat"]) <= max_km):
            return {"title": page["title"], "extract": tidy(page["extract"]),
                    "url": page["fullurl"]}
    return None


@lru_cache(maxsize=256)  # one lake's background is fetched once per server run
def background(lake: str, bbox: tuple, url: str, user_agent: str, sentences: int,
               max_km: float) -> dict | None:
    params = urllib.parse.urlencode({
        "action": "query", "format": "json", "formatversion": 2,
        "generator": "search", "gsrsearch": query_for(lake), "gsrlimit": 5,  # top 5 results
        "prop": "coordinates|extracts|info", "inprop": "url",         # point, text, link
        "exintro": 1, "explaintext": 1, "exsentences": sentences,     # first sentences, no HTML
        "exlimit": "max", "colimit": "max"})
    reply = _fetch(f"{url}?{params}", user_agent)
    return pick(reply.get("query", {}).get("pages", []), list(bbox), max_km)
