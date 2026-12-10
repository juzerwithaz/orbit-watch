"""Turn a lake's change.tif into a picture a web map can lay over the satellite imagery.

Web maps (MapLibre, Google Maps, ...) draw the world in "Web Mercator" (EPSG:3857). Our
rasters are in UTM, whose grid is slightly rotated and stretched relative to it, so we
re-project the change map onto a Web Mercator grid first. Then the image is a plain
rectangle on the web map, and its 4 corners (in longitude/latitude) are all MapLibre needs.

Only the change itself is coloured (lost / new / permanent water); everything else is
transparent so the satellite image shows through. The result is cached next to change.tif.
"""

import json

import numpy as np
import rasterio
from matplotlib.colors import to_rgba
from PIL import Image
from rasterio.warp import Resampling, calculate_default_transform, reproject, transform_bounds

from pipeline.change import CHANGE_COLOURS

WEB_MERCATOR = "EPSG:3857"


def make_overlay(change_tif, out_png) -> list[list[float]]:
    """Write out_png; return its corners [[lon, lat] x 4]: top-left, top-right,
    bottom-right, bottom-left (the order MapLibre's image source wants)."""
    with rasterio.open(change_tif) as src:
        transform, width, height = calculate_default_transform(
            src.crs, WEB_MERCATOR, src.width, src.height, *src.bounds)
        codes = np.zeros((height, width), np.uint8)
        # Nearest neighbour: these are class codes, never blend them.
        reproject(rasterio.band(src, 1), codes, dst_transform=transform, dst_crs=WEB_MERCATOR,
                  resampling=Resampling.nearest)
    rgba = np.zeros((height, width, 4), np.uint8)
    for code, colour in CHANGE_COLOURS.items():
        rgba[codes == code] = [round(255 * c) for c in to_rgba(colour)]
    Image.fromarray(rgba, "RGBA").save(out_png)

    left, top = transform @ (0, 0)
    right, bottom = transform @ (width, height)
    west, south, east, north = transform_bounds(WEB_MERCATOR, "EPSG:4326",
                                                left, bottom, right, top)
    return [[west, north], [east, north], [east, south], [west, south]]


def overlay_for(folder) -> list[list[float]]:
    """Corners of the lake's overlay, (re)making overlay.png only if change.tif is newer."""
    png, meta, tif = folder / "overlay.png", folder / "overlay.json", folder / "change.tif"
    if not png.exists() or not meta.exists() or png.stat().st_mtime < tif.stat().st_mtime:
        meta.write_text(json.dumps(make_overlay(tif, png)))
    return json.loads(meta.read_text())
