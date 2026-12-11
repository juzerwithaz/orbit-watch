"""Step 3: load ONE Sentinel-2 date over our area and save a true-colour preview.

Checks that loading works and that our AOI box really sits over the lake.

Run:  uv run python -m pipeline.load_scene --date 2024-03-10 [--lake puzhal]
"""

import argparse

import numpy as np
import odc.stac
import planetary_computer
import xarray as xr
from PIL import Image
from pystac_client import Client

from pipeline.config import ROOT, add_lake_arg, lake_dir, load_aoi, load_settings, utm_crs


def find_items(settings: dict, aoi: dict, date: str, sign: bool = True) -> list:
    catalog = Client.open(
        settings["stac"]["url"],
        # Asset links on Planetary Computer need a short-lived token (~1 hour) to download.
        # sign_inplace adds that token to every item the search returns. Long jobs pass
        # sign=False and sign each batch just before reading it, so tokens can't expire.
        modifier=planetary_computer.sign_inplace if sign else None,
    )
    search = catalog.search(
        collections=[settings["stac"]["collection"]], intersects=aoi, datetime=date
    )
    return list(search.items())


def load_items(items: list, settings: dict, aoi: dict) -> xr.Dataset:
    return odc.stac.load(
        items,
        bands=settings["bands"]["load"],
        geopolygon=aoi,  # cut out only our box, not the whole 110 km tile
        crs=utm_crs(aoi) if settings["grid"]["crs"] == "auto" else settings["grid"]["crs"],
        resolution=settings["grid"]["resolution"],  # every band on the same 10 m grid
        # Both tiles (44PLV, 44PMV) from the same pass -> merged into ONE image per day.
        groupby="solar_day",
        # How 20 m bands become 10 m: smooth for reflectance, but SCL holds class codes
        # (e.g. 9 = cloud) and averaging codes is meaningless, so nearest neighbour.
        resampling={"*": "bilinear", "SCL": "nearest"},
        # Download several files at once (threads), instead of one after another.
        pool=settings["stac"].get("download_threads", 1),
    )


def stretch(band: np.ndarray, clear=None, low: float = 2, high: float = 98) -> np.ndarray:
    """Scale a band to 0-255 for display, clipping the darkest/brightest 2 %.

    clear: optional True/False array. If given, only those pixels set the brightness range,
    so bright clouds don't make the ground look black.
    """
    use = band > 0 if clear is None else (band > 0) & clear  # 0 = nodata
    lo, hi = np.percentile(band[use], [low, high])
    return (np.clip((band - lo) / (hi - lo), 0, 1) * 255).astype(np.uint8)


def true_colour(scene: xr.Dataset, clear=None) -> np.ndarray:
    """(rows, cols, 3) uint8 image. True colour = red, green, blue, like a normal photo."""
    return np.dstack([stretch(scene[b].values, clear) for b in ("B04", "B03", "B02")])


def save_png(rgb: np.ndarray, path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgb).save(path)


def main() -> None:
    settings = load_settings()
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default="2024-03-10", help="YYYY-MM-DD")
    add_lake_arg(parser, settings)
    args = parser.parse_args()
    aoi = load_aoi(settings, args.lake)
    items = find_items(settings, aoi, args.date)
    print(f"{len(items)} items on {args.date}:", [it.id for it in items])

    ds = load_items(items, settings, aoi)
    scene = ds.isel(time=0)  # one day -> drop the time axis

    print(f"\nGrid: {scene.sizes['y']} rows x {scene.sizes['x']} cols, "
          f"CRS EPSG:{ds.odc.crs.epsg}, pixel {ds.odc.geobox.resolution.x:.0f} m")
    for band in settings["bands"]["load"]:
        v = scene[band].values
        print(f"  {band:<4} dtype={v.dtype}  min={v.min():>5}  max={v.max():>5}")

    out = lake_dir(settings, "previews", args.lake) / f"{args.date}_true_colour.png"
    save_png(true_colour(scene), out)
    print(f"\nSaved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
