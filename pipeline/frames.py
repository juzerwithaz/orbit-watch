"""One small picture per month for the web app's "play through time" view.

  clear month   the true-colour photo (Sentinel-2)
  cloudy month  the radar image (Sentinel-1): grey land, water tinted blue
Both get the same bright line around the water, so the eye can follow the shoreline from month
to month even when the picture switches from photo to radar.

The pictures lie on the same map corners as the other layers (server/overlay.py).
"""

import numpy as np
from PIL import Image
from rasterio.warp import Resampling, calculate_default_transform, reproject
from scipy.ndimage import binary_dilation

WEB_MERCATOR = "EPSG:3857"
MAX_SIZE = 1200  # pixels along the longer side: sharp enough on a screen, small to download
SHORE = np.array([255, 214, 64])  # the shoreline's colour: not found in water, land or cloud


def photo(rgb: np.ndarray) -> np.ndarray:
    """Reflectance (3, H, W), NaN = hidden by cloud -> RGBA bytes (4, H, W), clear where
    hidden. Same fixed brightness every month, so a darker picture means a darker lake."""
    seen = np.isfinite(rgb).all(0)
    bright = np.clip(np.nan_to_num(rgb) / 0.25, 0, 1) ** 0.8  # lift the shadows a little
    return np.concatenate([(bright * 255), seen[None] * 255]).astype(np.uint8)


def radar_picture(echo: np.ndarray, water: np.ndarray) -> np.ndarray:
    """Smoothed VV/VH decibels (2, H, W) -> RGBA bytes: brighter = stronger echo."""
    grey = np.clip((np.nan_to_num(echo[0], nan=-25) + 22) / 22, 0, 1) * 235
    out = np.stack([grey, grey, grey, np.isfinite(echo[0]) * 255.0])
    out[:3, water] = out[:3, water] * 0.4 + np.array([[18], [66], [128]])
    return out.astype(np.uint8)


def draw_frame(picture: np.ndarray, water: np.ndarray, transform, crs, out) -> None:
    """Re-project to the web map's grid, draw the shoreline, save as WebP."""
    h, w = water.shape
    left, top = transform.c, transform.f
    bounds = (left, top + h * transform.e, left + w * transform.a, top)
    _, width, height = calculate_default_transform(crs, WEB_MERCATOR, w, h, *bounds)
    shrink = min(1, MAX_SIZE / max(width, height))
    grid, width, height = calculate_default_transform(
        crs, WEB_MERCATOR, w, h, *bounds,
        dst_width=round(width * shrink), dst_height=round(height * shrink))

    def to_web(data, how):
        result = np.zeros((*data.shape[:-2], height, width), np.uint8)
        reproject(data, result, src_transform=transform, src_crs=crs,
                  dst_transform=grid, dst_crs=WEB_MERCATOR, resampling=how)
        return result

    image = to_web(picture, Resampling.average if shrink < 1 else Resampling.nearest)
    lake = to_web(water.astype(np.uint8), Resampling.nearest) == 1
    shore = binary_dilation(lake, iterations=1) & ~lake
    image[:3, shore], image[3, shore] = SHORE[:, None], 255
    Image.fromarray(np.moveaxis(image, 0, -1), "RGBA").save(out, quality=78, method=4)
