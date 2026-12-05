# Learning log

One short note per step: what we built, why, and what I should be able to explain.

---

## Step 1: Repo skeleton (week 1)

**Built:** folders (`config/`, `pipeline/`, `docs/`, `tests/`), `.gitignore`, `pyproject.toml`,
`.python-version`, `config/aoi.geojson`, `config/settings.toml`.

**Why:**
- **uv + Python 3.11.** Geospatial libraries (rasterio/GDAL) and PyTorch ship ready-made Windows
  builds for 3.11 reliably; newer Pythons often lag. uv installs a project-only Python and pins
  exact package versions in `uv.lock`, so anyone gets the same environment with `uv sync`.
- **Settings in config files, not code.** The area (a GeoJSON polygon) and date range can change
  without touching code. Switching to Pallikaranai is a one-file edit.
- **`data/` is git-ignored.** Satellite rasters are huge and can always be re-downloaded.
- **Dependencies added only when a step needs them**, so I can say why each one is there.

**I should be able to explain:**
- What GeoJSON is: a text format for shapes on a map. Coordinates are `[longitude, latitude]`
  (x first!) in WGS84 / EPSG:4326, the "normal GPS" coordinate system.
- Why the area is about 9 × 9 km: big enough for the whole lake and surroundings, small enough to
  download and process quickly (≈ 900 × 900 pixels at 10 m).

---

## Step 2: Scene search (week 1)

**Built:** `pipeline/config.py` (loads settings + AOI) and `pipeline/search_scenes.py`.

**Concepts:**
- **STAC** (SpatioTemporal Asset Catalog): a standard way to describe and search satellite images.
  Each image is an **item** (metadata: date, footprint, cloud cover) with **assets** (links to the
  actual band files). Searching only downloads metadata, so it's fast and free.
- **Sentinel-2 L2A**: "Level-2A" = surface reflectance, already corrected for the atmosphere.
  Level-1C would be "top of atmosphere" (includes haze), so less comparable between dates.
- **MGRS tile**: Sentinel-2 cuts the world into ~110 × 110 km tiles (e.g. `44PMV`).

**Result (2024, Chembarambakkam):**
- 140 items, but our area sits on the **edge of two overlapping tiles** (`44PLV`, `44PMV`), so each
  satellite pass appears twice → **70 unique dates**, one every ~5 days.
- Clear season: Feb–Apr (and a few days in Oct). May–Sep and Nov–Dec are mostly cloudy:
  no scene under 20 % cloud at all from May to September. The monsoon problem is real.

**I should be able to explain:**
- Why `eo:cloud_cover` is only a rough guide: it's the cloud % of the whole 110 km tile, not of our
  9 km box. A "60 % cloudy" tile can be clear over the lake, and vice versa. That's why the next
  steps mask clouds **per pixel** using the SCL layer instead of throwing away whole scenes.
- Why the two-tile duplicate matters: when loading data we must merge both tiles of the same day
  into one image, otherwise every date is counted twice.
