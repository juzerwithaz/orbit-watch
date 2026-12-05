"""Load settings and the area of interest (AOI) from the config/ folder."""

import json
import tomllib
from pathlib import Path

# Project root = the folder above pipeline/. Paths in settings are relative to it.
ROOT = Path(__file__).resolve().parent.parent


def load_settings(path: Path = ROOT / "config" / "settings.toml") -> dict:
    with open(path, "rb") as f:  # tomllib needs the file opened in binary mode
        return tomllib.load(f)


def load_aoi(settings: dict) -> dict:
    """Return the AOI polygon as a GeoJSON geometry dict (lon/lat, EPSG:4326)."""
    with open(ROOT / settings["area"]["aoi_file"], encoding="utf-8") as f:
        collection = json.load(f)
    # The file is a FeatureCollection with one feature; we only need its geometry.
    return collection["features"][0]["geometry"]
