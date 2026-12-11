"""Turn a lake's result rasters into pictures a web map can lay over the satellite imagery,
and read the values at one point.

Web maps (MapLibre, Google Maps, ...) draw the world in "Web Mercator" (EPSG:3857). Our
rasters are in UTM, whose grid is slightly rotated and stretched relative to it, so we
re-project onto a Web Mercator grid first. Then each picture is a plain rectangle on the web
map, and its 4 corners (in longitude/latitude) are all MapLibre needs.

Layers (one PNG each, cached next to the rasters, remade when the raster is newer):
  change            lost / drier / new / wetter / permanent in their colours
  water_before      how often each pixel was water in the early period, light -> dark blue
  water_after       the same for the recent period
Anything with nothing to show is transparent, so the satellite image shows through.
The two water layers also hide pixels ESA WorldCover calls built-up (dark roofs can look like
water), the same rule the change step uses. The point values (values_at) stay unfiltered.
"""

import json

import numpy as np
import rasterio
from matplotlib import colormaps
from matplotlib.colors import to_rgba
from PIL import Image
from rasterio.warp import Resampling, calculate_default_transform, reproject, transform_bounds
from rasterio.warp import transform as warp_points

from pipeline.change import CHANGE_COLOURS, CHANGE_NAMES

WEB_MERCATOR = "EPSG:3857"
MIN_SHOWN_FREQUENCY = 0.1  # water in under 10 % of months: probably noise, leave it clear


def colour_change(codes: np.ndarray) -> np.ndarray:
    rgba = np.zeros(codes.shape + (4,), np.uint8)
    for code, colour in CHANGE_COLOURS.items():
        rgba[codes == code] = [round(255 * c) for c in to_rgba(colour)]
    return rgba


def colour_frequency(freq: np.ndarray) -> np.ndarray:
    """Sequential blues: one hue, light (rarely water) -> dark (always water)."""
    # Start the ramp at 0.3 so even "10 % of months" is visible on the satellite image.
    rgba = (colormaps["Blues"](0.3 + 0.7 * np.nan_to_num(freq)) * 255).astype(np.uint8)
    rgba[~(freq >= MIN_SHOWN_FREQUENCY)] = 0  # NaN (never seen clearly) also clear
    return rgba


LAYERS = {  # layer -> (raster file, nodata fill, hide roofs?, colouring)
    "change": ("change.tif", 0, False, colour_change),  # roofs already handled in the change step
    "water_before": ("frequency_before.tif", np.nan, True, colour_frequency),
    "water_after": ("frequency_after.tif", np.nan, True, colour_frequency),
}


def make_overlay(tif, out_png, fill, colour, builtup: np.ndarray | None = None,
                 ) -> list[list[float]]:
    """Write out_png; return its corners [[lon, lat] x 4]: top-left, top-right,
    bottom-right, bottom-left (the order MapLibre's image source wants).
    builtup: optional True/False map on the SAME grid as tif; those pixels are left clear."""
    with rasterio.open(tif) as src:
        data = src.read(1)
        if builtup is not None:
            data = np.where(builtup, fill, data).astype(data.dtype)
        transform, width, height = calculate_default_transform(
            src.crs, WEB_MERCATOR, src.width, src.height, *src.bounds)
        values = np.full((height, width), fill, data.dtype)
        # Nearest neighbour: never blend class codes, and keep sharp pixels for frequencies.
        reproject(data, values, src_transform=src.transform, src_crs=src.crs,
                  src_nodata=fill, dst_transform=transform, dst_crs=WEB_MERCATOR,
                  dst_nodata=fill, resampling=Resampling.nearest)
    Image.fromarray(colour(values), "RGBA").save(out_png)

    left, top = transform @ (0, 0)
    right, bottom = transform @ (width, height)
    west, south, east, north = transform_bounds(WEB_MERCATOR, "EPSG:4326",
                                                left, bottom, right, top)
    return [[west, north], [east, north], [east, south], [west, south]]


def overlay_for(folder, layer: str = "change", worldcover_tif=None,
                builtup_code: int = 50) -> list[list[float]]:
    """Corners of one layer's picture, (re)making overlay_<layer>.png only when needed.
    worldcover_tif: the lake's WorldCover map, used to hide roofs on the water layers."""
    name, fill, hide_roofs, colour = LAYERS[layer]
    tif = folder / name
    png, meta = folder / f"overlay_{layer}.png", folder / f"overlay_{layer}.json"
    if not png.exists() or not meta.exists() or png.stat().st_mtime < tif.stat().st_mtime:
        builtup = None
        if hide_roofs and worldcover_tif is not None and worldcover_tif.exists():
            with rasterio.open(worldcover_tif) as wc:
                builtup = wc.read(1) == builtup_code
        meta.write_text(json.dumps(make_overlay(tif, png, fill, colour, builtup)))
    return json.loads(meta.read_text())


def values_at(folder, lon: float, lat: float) -> dict | None:
    """Water frequency before/after and the change class at one point; None if outside."""
    out = {}
    for key, name in (("water_before", "frequency_before.tif"),
                      ("water_after", "frequency_after.tif"), ("change", "change.tif")):
        with rasterio.open(folder / name) as src:
            # Check in lon/lat first: a point far away (outside this UTM zone's strip) can't
            # even be converted to the raster's projection.
            west, south, east, north = transform_bounds(src.crs, "EPSG:4326", *src.bounds)
            if not (west <= lon <= east and south <= lat <= north):
                return None
            (x,), (y,) = warp_points("EPSG:4326", src.crs, [lon], [lat])
            row, col = src.index(x, y)
            if not (0 <= row < src.height and 0 <= col < src.width):
                return None
            value = src.read(1, window=((row, row + 1), (col, col + 1)))[0, 0]
        out[key] = (None if np.isnan(value) else round(float(value), 2)) \
            if key != "change" else CHANGE_NAMES.get(int(value), "no data")
    return out
