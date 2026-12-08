"""Spectral indices: simple per-pixel formulas that combine bands."""

import numpy as np


def mndwi(green: np.ndarray, swir: np.ndarray) -> np.ndarray:
    """Modified Normalised Difference Water Index = (Green - SWIR) / (Green + SWIR).

    Use B03 (green) and B11 (shortwave infrared, ~1.6 um), as reflectance.
    Water reflects some green light but absorbs almost all SWIR -> MNDWI > 0.
    Soil, buildings and plants reflect plenty of SWIR -> MNDWI < 0.
    Range is -1..1. "Normalised" = dividing by the sum, so the result doesn't depend on
    how bright the scene is overall (sun angle, haze), only on the ratio between bands.
    """
    with np.errstate(divide="ignore", invalid="ignore"):  # 0/0 -> NaN, that's fine
        return (green - swir) / (green + swir)


def ndvi(red: np.ndarray, nir: np.ndarray) -> np.ndarray:
    """Normalised Difference Vegetation Index = (NIR - Red) / (NIR + Red).

    Use B04 (red) and B08 (near infrared). Healthy plants absorb red light (for
    photosynthesis) and strongly reflect near infrared -> NDVI high (0.4+).
    Bare soil, sand and roofs -> low (around 0.1-0.2). Water -> below 0.
    """
    with np.errstate(divide="ignore", invalid="ignore"):
        return (nir - red) / (nir + red)
