"""Download ESA WorldCover (a free 10 m world land-cover map) for one lake.

We use its "built-up" class twice: when pre-drawing labels, and in the change step to ignore
"water" on roofs. Buildings barely change in a few years, so a 2021 map is good enough. Water and bare soil change with the seasons, so
those come from our own monthly images instead.

The map is loaded onto EXACTLY the same pixel grid as our composites, so pixel (r, c)
means the same 10 m spot in both. Writes data/worldcover/<lake>.tif (one band, class codes).

Run:  uv run python -m pipeline.worldcover --lake puzhal
"""

import argparse

import numpy as np
import odc.stac
import planetary_computer
import rasterio
from odc.geo.geobox import GeoBox
from pystac_client import Client

from pipeline.config import ROOT, add_lake_arg, lake_dir, load_aoi, load_settings

# WorldCover class codes -> names (from the product manual).
WORLDCOVER = {10: "tree cover", 20: "shrubland", 30: "grassland", 40: "cropland",
              50: "built-up", 60: "bare / sparse vegetation", 70: "snow and ice",
              80: "permanent water", 90: "herbaceous wetland", 95: "mangroves",
              100: "moss and lichen"}


def composite_grid(settings: dict, lake: str) -> GeoBox:
    """The pixel grid of our composites: size, position and projection. Every month of a
    lake is on the same grid, so any one of them will do."""
    folder = lake_dir(settings, "composite", lake)
    first = min(folder.glob("*.tif"), key=lambda p: p.name)
    with rasterio.open(first) as src:
        return GeoBox((src.height, src.width), src.transform, src.crs)


def load_worldcover(settings: dict, lake: str, year: str | None = None) -> np.ndarray:
    """WorldCover class codes on the lake's composite grid. year: "2020" or "2021" (the two
    maps ESA made); default from settings."""
    wc = settings["worldcover"]
    catalog = Client.open(settings["stac"]["url"], modifier=planetary_computer.sign_inplace)
    items = list(catalog.search(collections=[wc["collection"]],
                                intersects=load_aoi(settings, lake),
                                datetime=year or wc["year"]).items())
    ds = odc.stac.load(items, bands=["map"], geobox=composite_grid(settings, lake),
                       # class codes: never average them, take the nearest pixel
                       resampling="nearest", groupby="solar_day")
    return ds["map"].isel(time=0).values.astype(np.uint8)


def save_worldcover(settings: dict, lake: str) -> np.ndarray:
    """Download WorldCover for a lake, save it, and return the class codes."""
    classes = load_worldcover(settings, lake)
    grid = composite_grid(settings, lake)
    out = lake_dir(settings, "worldcover", lake).with_suffix(".tif")
    out.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out, "w", driver="GTiff", height=grid.shape[0], width=grid.shape[1],
                       count=1, dtype="uint8", crs=grid.crs.to_wkt(),
                       transform=grid.affine, compress="deflate") as dst:
        dst.write(classes, 1)
    return classes


def worldcover_for(settings: dict, lake: str) -> np.ndarray:
    """The saved WorldCover map for a lake, downloading it only the first time."""
    path = lake_dir(settings, "worldcover", lake).with_suffix(".tif")
    if path.exists():
        with rasterio.open(path) as src:
            return src.read(1)
    return save_worldcover(settings, lake)


def main() -> None:
    settings = load_settings()
    parser = argparse.ArgumentParser()
    add_lake_arg(parser, settings)
    args = parser.parse_args()

    classes = save_worldcover(settings, args.lake)
    grid = composite_grid(settings, args.lake)
    out = lake_dir(settings, "worldcover", args.lake).with_suffix(".tif")

    codes, counts = np.unique(classes, return_counts=True)
    print(f"Saved {out.relative_to(ROOT)}  ({grid.shape[1]} x {grid.shape[0]} px)")
    for code, n in zip(codes, counts):
        print(f"  {code:>3} {WORLDCOVER.get(int(code), 'no data'):<26} {n / classes.size:6.1%}")


if __name__ == "__main__":
    main()
