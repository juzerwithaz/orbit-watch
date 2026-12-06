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


def load_aoi(settings: dict, lake: str | None = None) -> dict:
    """Return a lake's area as a GeoJSON geometry dict (lon/lat, EPSG:4326)."""
    lake = lake or settings["area"]["default_lake"]
    with open(ROOT / settings["area"]["lakes_dir"] / f"{lake}.geojson", encoding="utf-8") as f:
        collection = json.load(f)
    # The file is a FeatureCollection with one feature; we only need its geometry.
    return collection["features"][0]["geometry"]


def lake_dir(settings: dict, section: str, lake: str) -> Path:
    """Output folder for one lake, e.g. data/composites/puzhal/."""
    return ROOT / settings[section]["out_dir"] / lake


def add_lake_arg(parser: argparse.ArgumentParser, settings: dict) -> None:
    parser.add_argument("--lake", default=settings["area"]["default_lake"],
                        choices=list_lakes(settings), help="which lake (file in config/lakes/)")
