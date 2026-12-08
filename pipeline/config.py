"""Load settings and lake areas (AOIs) from the config/ folder."""

import argparse
import json
import tomllib
from pathlib import Path

# Project root = the folder above pipeline/. Paths in settings are relative to it.
ROOT = Path(__file__).resolve().parent.parent


def load_settings(path: Path = ROOT / "config" / "settings.toml") -> dict:
    with open(path, "rb") as f:  # tomllib needs the file opened in binary mode
        return tomllib.load(f)


def list_lakes(settings: dict) -> list[str]:
    """Every lake we know = every GeoJSON file in config/lakes/."""
    return sorted(p.stem for p in (ROOT / settings["area"]["lakes_dir"]).glob("*.geojson"))


def list_requested(settings: dict) -> list[str]:
    """Lakes requested later (data/lakes/). Kept apart: they are never used for training."""
    return sorted(p.stem for p in (ROOT / settings["area"]["requested_dir"]).glob("*.geojson"))


def lake_file(settings: dict, lake: str) -> Path:
    built_in = ROOT / settings["area"]["lakes_dir"] / f"{lake}.geojson"
    return built_in if built_in.exists() else ROOT / settings["area"]["requested_dir"] / f"{lake}.geojson"


def load_aoi(settings: dict, lake: str | None = None) -> dict:
    """Return a lake's area as a GeoJSON geometry dict (lon/lat, EPSG:4326)."""
    lake = lake or settings["area"]["default_lake"]
    with open(lake_file(settings, lake), encoding="utf-8") as f:
        collection = json.load(f)
    # The file is a FeatureCollection with one feature; we only need its geometry.
    return collection["features"][0]["geometry"]


def utm_crs(aoi: dict) -> str:
    """The UTM zone (as an EPSG code) for the centre of an area. Zones are 6 degrees of
    longitude wide, numbered 1..60 from 180 W; 326xx = northern half, 327xx = southern."""
    lons, lats = zip(*aoi["coordinates"][0])
    lon, lat = (min(lons) + max(lons)) / 2, (min(lats) + max(lats)) / 2
    zone = int((lon + 180) // 6) % 60 + 1
    return f"EPSG:{(32600 if lat >= 0 else 32700) + zone}"


def lake_dir(settings: dict, section: str, lake: str) -> Path:
    """Output folder for one lake, e.g. data/composites/puzhal/."""
    return ROOT / settings[section]["out_dir"] / lake


def add_lake_arg(parser: argparse.ArgumentParser, settings: dict) -> None:
    parser.add_argument("--lake", default=settings["area"]["default_lake"],
                        choices=list_lakes(settings) + list_requested(settings),
                        help="which lake (file in config/lakes/ or data/lakes/)")
