"""Place search: "Hussain Sagar" -> a few matches, each with a ready-made box.

Uses Nominatim, OpenStreetMap's free search ("geocoding" = place name -> coordinates). Its
usage rules, which this module follows:
  - at most 1 request per second  -> a lock + a timestamp make callers wait their turn
  - cache results                 -> the same search twice only asks Nominatim once
  - identify the app              -> a User-Agent header (browsers can't set one, which is
                                     why the search goes through our API, not the browser)
  - no search-as-you-type         -> the web page searches only when you press Enter
"""

import json
import threading
import time
import urllib.parse
import urllib.request
from functools import lru_cache

_lock = threading.Lock()
_last_call = 0.0


class SearchError(Exception):
    """Nominatim couldn't be reached or answered badly."""


def _fetch(url: str, user_agent: str) -> list[dict]:
    """GET the URL, at most once per second across the whole server."""
    global _last_call
    with _lock:  # one request at a time; the next one waits here
        wait = 1.0 - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        try:
            request = urllib.request.Request(url, headers={"User-Agent": user_agent})
            with urllib.request.urlopen(request, timeout=10) as response:
                return json.load(response)
        except (OSError, ValueError) as e:  # network down, timeout, bad JSON
            raise SearchError(f"place search is unavailable right now ({e})") from e
        finally:
            _last_call = time.monotonic()


def with_margin(south: float, north: float, west: float, east: float,
                margin: float) -> list[float]:
    """[west, south, east, north], grown by `margin` of its size on every side, so the
    whole shore is inside the box (and at least ~200 m for tiny ponds)."""
    pad_lat = max((north - south) * margin, 0.002)
    pad_lon = max((east - west) * margin, 0.002)
    return [round(west - pad_lon, 5), round(south - pad_lat, 5),
            round(east + pad_lon, 5), round(north + pad_lat, 5)]


def parse(results: list[dict], margin: float) -> list[dict]:
    """Nominatim's answer -> what the web page needs."""
    out = []
    for r in results:
        south, north, west, east = (float(v) for v in r["boundingbox"])  # its order!
        out.append({
            "name": r.get("name") or r["display_name"].split(",")[0],
            "place": r["display_name"],             # "Hussain Sagar, Hyderabad, ..., India"
            "kind": r.get("type", "").replace("_", " "),  # e.g. "water", "reservoir"
            "lon": float(r["lon"]), "lat": float(r["lat"]),
            "bbox": with_margin(south, north, west, east, margin),
        })
    return out


@lru_cache(maxsize=512)  # remembers the last 512 different searches
def search(query: str, url: str, user_agent: str, max_results: int, margin: float) -> tuple:
    params = urllib.parse.urlencode({"q": query, "format": "jsonv2", "limit": max_results,
                                     "accept-language": "en"})  # English names, e.g. for slugs
    # A tuple, not a list: cached values must not be changed by whoever receives them.
    return tuple(parse(_fetch(f"{url}?{params}", user_agent), margin))
