"""Step 2: find every Sentinel-2 L2A scene over our area for one year.

Prints one line per scene (date, tile, cloud cover) and a per-month summary.
Nothing is downloaded: STAC search only returns metadata ("items").

Run:  uv run python -m pipeline.search_scenes [--lake puzhal]
"""

from collections import defaultdict

from pystac_client import Client

import argparse

from pipeline.config import add_lake_arg, load_aoi, load_settings

# Scenes under this cloud cover are "probably usable". Only for the summary here;
# real cloud handling happens per pixel in a later step.
LOW_CLOUD = 20.0


def search_scenes(settings: dict, aoi: dict) -> list:
    catalog = Client.open(settings["stac"]["url"])
    search = catalog.search(
        collections=[settings["stac"]["collection"]],
        intersects=aoi,  # any scene that touches our polygon
        datetime=f"{settings['search']['start']}/{settings['search']['end']}",
    )
    # .items() pages through results lazily; list() fetches all pages.
    return list(search.items())


def main() -> None:
    settings = load_settings()
    parser = argparse.ArgumentParser()
    add_lake_arg(parser, settings)
    aoi = load_aoi(settings, parser.parse_args().lake)
    items = search_scenes(settings, aoi)
    items.sort(key=lambda it: it.datetime)

    print(f"{'date':<12}{'tile':<8}{'cloud %':>8}")
    by_month = defaultdict(list)
    tiles = defaultdict(int)
    for it in items:
        # eo:cloud_cover = % cloud over the WHOLE ~110 x 110 km tile, not just our area.
        cloud = it.properties["eo:cloud_cover"]
        tile = it.properties["s2:mgrs_tile"]
        print(f"{it.datetime:%Y-%m-%d}  {tile:<8}{cloud:>7.1f}")
        by_month[f"{it.datetime:%Y-%m}"].append(cloud)
        tiles[tile] += 1

    print(f"\nTotal scenes: {len(items)}")
    print("Scenes per tile:", dict(tiles))
    print(f"\n{'month':<9}{'scenes':>7}{f'<{LOW_CLOUD:.0f}% cloud':>12}{'min cloud %':>13}")
    for month, clouds in sorted(by_month.items()):
        low = sum(c < LOW_CLOUD for c in clouds)
        print(f"{month:<9}{len(clouds):>7}{low:>12}{min(clouds):>13.1f}")


if __name__ == "__main__":
    main()
