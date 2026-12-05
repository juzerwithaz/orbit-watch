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

---

## Step 3: Load one scene (week 1)

**Built:** `pipeline/load_scene.py`, plus `[grid]` and `[bands]` in `config/settings.toml`.
Saves `data/previews/2024-03-10_true_colour.png`.

**Concepts:**
- **Signing (planetary-computer).** Searching is open, but downloading the band files needs a
  short-lived token. `planetary_computer.sign_inplace` adds it to each item's links. Still free,
  no account.
- **odc-stac** turns STAC items into an **xarray Dataset**: one 2-D array per band (y, x) plus a
  time axis, all on one shared pixel grid.
- **CRS / UTM.** We store everything in UTM zone 44N (EPSG:32644). UTM is measured in metres, so
  "10 m pixel" is exact and areas (km² of water) are easy to compute. Lat/lon degrees are not
  equal-sized squares.
- **Resampling.** B11/B12/SCL are 20 m; we put them on the 10 m grid. Reflectance bands use
  **bilinear** (smooth blend of neighbours). SCL uses **nearest**, because its values are class
  codes (4 = vegetation, 6 = water, 9 = high cloud...). Averaging codes 4 and 9 into 6.5 would
  be nonsense.
- **groupby="solar_day"** merges the two tiles (44PLV + 44PMV) of the same pass into one image.

**Result:** 889 × 916 pixels (≈ 8.9 × 9.2 km). The box sits well over the lake: open water in
the middle, the Chennai-Bengaluru highway on top, the embankment along the east side.
A few small clouds over the east edge: a good test for step 4.

**Gotcha found: the +1000 offset.** Values are digital numbers, not reflectance. Since processing
baseline 04.00 (Jan 2022), ESA adds 1000 to every value so that slightly negative readings
(common over water) aren't cut to 0. Our scene is baseline 05.10, so:
`reflectance = (DN - 1000) / 10000`. Planetary Computer doesn't put this in the metadata, so
we'll apply it ourselves when making composites (step 5). It matters for MNDWI later, because
the formula uses band *differences and ratios*, which an offset would distort.

**I should be able to explain:**
- Why all bands must share one grid before any per-pixel maths.
- Why SCL uses nearest-neighbour resampling.
- What the +1000 offset is and why ignoring it would bias a water index.

---

## Step 4: Cloud mask (week 1)

**Built:** `pipeline/cloud_mask.py` (`invalid_mask`, `valid_fraction`), `[cloud_mask]` in
settings, and before/after previews in `data/previews/<date>_cloud_mask.png`.

**Concepts:**
- **SCL (Scene Classification Layer).** ESA's processor gives every L2A pixel a class code:
  3 cloud shadow, 4 vegetation, 5 bare soil/built, 6 water, 7 unclassified, 8/9 cloud,
  10 thin cirrus... We mask classes `[0, 1, 3, 8, 9, 10]`.
- **Why cloud *shadows* too.** A shadow makes the ground dark, and dark looks like water to
  a water index. Unmasked shadows would create fake "new water".
- **Dilation / buffer.** Grow the mask outward by N pixels (`scipy.ndimage.binary_dilation`).
  SCL is made at 20 m and cloud edges are fuzzy, so the haze ring around a cloud is often
  labelled clear. We use 3 px = 30 m (the cyan rings in the preview).
- **Valid fraction** = share of pixels left after masking. It will decide later whether a month
  has enough clear data to trust.

**Evidence from our data:**
| Date | Tile cloud % (step 2) | Valid in our box (3 px buffer) |
|---|---|---|
| 2024-03-10 | 0.8-5.7 | 96.5 % |
| 2024-01-15 | 14.3-25.1 | 49.7 % |
| 2024-08-22 | 36.9-60.3 | (mostly clear in SCL: 1.6 % + 0.7 % cloud) |

The tile cloud % and our box's real cloudiness disagree a lot. That's why we mask per pixel.

**Decisions:**
- **Class 7 "unclassified" is NOT masked.** Drawn on the map, it traces the lake shoreline and
  wetland edges (mixed water/plant pixels the classifier isn't sure about). Masking it would
  remove exactly the pixels where change happens.
- **3 px buffer** costs 1-4 % of pixels and catches cloud fringes.

**Known weakness:** on 2024-01-15 SCL misses several small cumulus clouds and a thin haze over
the lake. No mask is perfect. Two defences come next: the **monthly median** (a missed cloud is
bright on one date, and the median of many dates ignores one odd value) and the valid-fraction
check. A possible later upgrade is a dedicated cloud-probability model (e.g. s2cloudless).

**I should be able to explain:**
- Why we mask shadows, not just clouds.
- Why we kept class 7, with the shoreline evidence.
- What dilation does and the trade-off (more safety vs fewer usable pixels).
- Why a single-date mask is not enough and the median helps.

---

## Step 5: Monthly composites (week 1)

**Built:** `pipeline/composites.py`, `[composite]` in settings. Output (git-ignored):
`data/composites/2024-01.tif ... 2024-12.tif` and `summary.csv`.

**What happens per month:**
1. Sign that month's items (fresh download tokens), load all its dates on our 10 m grid.
2. **DN -> reflectance:** `(DN - 1000) / 10000`, offset chosen per date from
   `s2:processing_baseline` (>= 04.00 has the +1000). 0 = no data -> NaN.
3. **Mask:** cloud mask from step 4 on each date; masked pixels become NaN.
4. **Median over time**, skipping NaN. Plus a `clear_count` band: clear looks per pixel.
5. Save as a **COG**, and record valid % in `summary.csv`.

**Concepts:**
- **Median composite.** Per pixel, take the middle value of all clear dates in the month.
  A cloud the mask missed is one extreme bright value; the median ignores it, a mean would
  not. Result: one clean image per month, comparable month to month.
- **NaN** ("not a number") marks "no data". `skipna` makes the median ignore it.
- **COG (Cloud-Optimized GeoTIFF):** a GeoTIFF stored in tiles (512 x 512) plus zoomed-out
  copies (overviews). A web map can fetch just the part/zoom it needs over HTTP. Our files
  are float32 reflectance, ~16-19 MB each, bands named B02...B12 + clear_count.
- **Valid fraction** of a month = share of pixels with at least one clear look.
  `< 0.8` -> flagged TOO CLOUDY.

**Results (2024):**
| Month | Dates | Valid % | Mean clear looks | Flag |
|---|---|---|---|---|
| Jan | 6 | 86.8 | 1.6 | |
| Feb | 6 | 99.1 | 2.6 | |
| Mar | 6 | 100.0 | 4.9 | |
| Apr | 6 | 100.0 | 4.7 | |
| May | 6 | 82.8 | 1.2 | |
| Jun | 6 | 100.0 | 1.0 | |
| Jul | 6 | 3.5 | 0.0 | TOO CLOUDY |
| Aug | 6 | 98.5 | 1.2 | |
| Sep | 4 | 31.2 | 0.3 | TOO CLOUDY |
| Oct | 7 | 100.0 | 3.2 | |
| Nov | 6 | 89.2 | 1.5 | |
| Dec | 5 | 42.6 | 0.5 | TOO CLOUDY |

- Mar/Apr are the "gold" months (~5 clear looks per pixel). Good months to compare across years.
- Many months pass on "valid %" but rest on ~1 clear look (Jun, Aug, May). Then the median is
  just that one date, and a missed cloud can't be voted out. The flag only checks coverage;
  `mean_clear_looks` tells us how much to trust a month.
- **Seasonal shrinking is visible:** Mar -> Jun -> Aug the western arm shrinks and the
  south-western arm dries out. Not encroachment, just season. This is exactly why the alert
  rules compare the same month across years.

**Engineering lesson (a real failure):** the first run crashed in October with
"not recognized as being in a supported file format". That's what rasterio says when an HTTP
download returns garbage (a network/server hiccup). Fixes:
- `odc.stac.configure_rio(cloud_defaults=True, GDAL_HTTP_MAX_RETRY=5, GDAL_HTTP_RETRY_DELAY=3)`:
  retry failed downloads.
- Sign each month just before reading it: download tokens last ~1 hour; a long job could
  otherwise outlive them.
The rerun gave identical numbers for Jan-Sep: the pipeline is deterministic.

**I should be able to explain:**
- Median vs mean for compositing, and why.
- Why we convert to reflectance before any maths (offset would distort band ratios).
- The difference between "valid %" (coverage) and "clear looks" (how many votes per pixel).
- What a COG is and why a web map wants it.

---

## Step 6: Visual check + first tests (end of week 1)

**Built:** `pipeline/indices.py` (`mndwi`), `pipeline/monthly_grid.py`
(-> `data/previews/2024_monthly_grid.png`), and `tests/` (8 tests, `uv run pytest`).

**Concepts:**
- **MNDWI** = (Green - SWIR) / (Green + SWIR) = (B03 - B11) / (B03 + B11).
  Water reflects a little green but absorbs almost all shortwave infrared -> positive.
  Soil, buildings and plants reflect lots of SWIR -> negative. Dividing by the sum
  ("normalised") makes it depend on the band *ratio*, not overall brightness.
- **Fixed display scale.** Every month uses the same reflectance range (0-0.25) and the same
  MNDWI range (-0.6..0.6). A per-image stretch would make a dim month look as bright as a
  sunny one and hide real change.
- **Unit tests** check small pieces of logic with tiny hand-made inputs, so they run in
  seconds without internet. `SimpleNamespace` fakes a STAC item with only the fields we use.

**What the grid shows (2024):**
- MNDWI separates the lake from land very clearly in every usable month: a good sign for the
  week-2 baseline.
- **Water strength changes with season.** Oct and Feb are deep blue (MNDWI ~0.5). Apr-Aug the
  lake interior is pale blue (~0.1-0.2): shallower, murkier or plant-covered water reflects
  more SWIR. So a single fixed threshold (e.g. "MNDWI > 0.3") would wrongly call much of the
  summer lake "not water". That's why the baseline will try **Otsu** (a threshold chosen
  per image from its own histogram) next week.
- The lake's outline shrinks from Mar to Aug and refills in Oct (north-east monsoon starts):
  seasonal, not encroachment.
- Jul, Sep, Dec are correctly flagged TOO CLOUDY (grey = no clear look).

**What the tests pin down:**
- Cloud classes masked, class 7 (shoreline) never masked.
- Buffer: scipy's default dilation shape is a "+" cross, so 1 step grows a single pixel to
  5 pixels (diagonals are reached only after 2 steps). Good to know if asked "is your buffer
  a circle?": it's roughly a diamond.
- Reflectance conversion uses the right offset per date (old vs new processing baseline),
  and 0 becomes NaN.
- MNDWI sign is right for water/land, and 0/0 gives NaN instead of crashing.

**I should be able to explain:**
- The MNDWI formula and why it works (physics: water absorbs SWIR).
- Why a fixed threshold is risky here (seasonal MNDWI strength), motivating Otsu.
- Why fixed display scales matter for comparing months.
- What a unit test is and why ours don't touch the network.

### Week 1 summary
Fetch (STAC) -> load on a 10 m UTM grid -> SCL cloud mask with 3 px buffer -> reflectance ->
monthly median COGs + valid/clear-look stats -> visual check. Three months of 2024 are too
cloudy (Jul, Sep, Dec); Mar/Apr are the most reliable months for year-to-year comparison.
