# OrbitWatch

Watching Chennai's lakes from space with free Sentinel-2 satellite images: how much water
each lake holds month by month, and (coming next) where water has been **lost to land**,
shown on a map with a timeline.

> OrbitWatch only ever reports a **detected change**. It does not say whether anything is
> legal or illegal: that needs official land and lease records.

![The four lakes, 10 March 2024](assets/lakes.jpg)
*Chembarambakkam, Puzhal (Red Hills), Pallikaranai marsh and Porur, 10 March 2024.*

## Progress

- [x] Search and download Sentinel-2 images for any lake (no account needed)
- [x] Hide clouds and cloud shadows, pixel by pixel
- [x] One clean, cloud-free image per month, with a "too cloudy" flag
- [x] Water map without machine learning (water index), plus lake area per month
- [x] Four lakes, with one kept aside to test on a lake the model never saw
- [x] Cut images into small squares, pick 200 to label, and set up labelling in QGIS
- [ ] Hand-label the 200 squares (water / sand-bare soil / built-up / other)
- [ ] Train a U-Net (deep learning) and compare it with the simple water map
- [ ] Detect lasting change, comparing the same month across years
- [ ] Web app: map, timeline slider, before/after swipe, list of lakes
- [ ] "Request a new lake" button that processes a new lake in the background

## How it works

1. **Find images.** Search Microsoft Planetary Computer's free copy of ESA's Sentinel-2
   archive for every image over the lake's box in a date range.
2. **Load.** Cut out the lake's box and put all bands on one 10 m grid
   (blue, green, red, near-infrared, two shortwave-infrared bands, and the scene
   classification layer).
3. **Hide clouds.** Each image comes with a layer that labels every pixel (cloud, shadow,
   water, plants...). Clouds, shadows and thin cirrus are blanked out, plus a 30 m margin.
4. **Monthly image.** Convert raw values to real reflectance, then take the **median** of
   all clear looks in the month for every pixel. A cloud the mask missed is one odd bright
   value, and the median ignores it.
5. **Water map.** The water index MNDWI = (green - SWIR) / (green + SWIR). Water absorbs
   shortwave infrared, so it scores above 0; land scores below. Water = MNDWI > 0.

## Results so far (Chembarambakkam, 2024)

**Cloud mask.** Left: original. Right: hidden pixels in magenta, the extra 30 m margin in cyan.

![Cloud mask before and after](assets/cloud_mask.jpg)

**Every month at a glance** (true colour + water index; blue = water, grey = no clear look).
July, September and December are too cloudy (monsoon).

![All months of 2024](assets/monthly_grid.jpg)

**Water area per month.** About 19-22 km² from February to June, lowest in August
(~18 km²), partly back by October. Hollow dots are cloudy months where the area is undercounted.

![Water area per month](assets/water_area.png)

| Month | Water (km²) | Month | Water (km²) |
|---|---|---|---|
| Jan | 19.6 | Jul | too cloudy |
| Feb | 21.9 | Aug | 17.8 |
| Mar | 21.2 | Sep | too cloudy |
| Apr | 20.6 | Oct | 19.1 |
| May | 19.3 | Nov | 15.5 (part cloudy) |
| Jun | 20.8 | Dec | too cloudy |

**Why "MNDWI > 0".** Pixel counts by water index: land on the left, water on the right.
The automatic Otsu threshold (orange) moves from month to month; the fixed 0 (blue) doesn't,
so a change in area means the water changed, not the rule.

![Water index histograms](assets/mndwi_histograms.png)

## Design decisions (and why)

- **Real reflectance first.** Since 2022, ESA adds +1000 to every raw value. We subtract it
  (per image, by processing version) before any maths, or the water index would be biased.
- **Keep "unclassified" pixels.** The cloud layer's "unclassified" class traces the lake
  shoreline (half water, half land). Masking it would delete exactly where change happens.
- **Median, not average,** for monthly images: robust to clouds the mask misses.
- **Fixed threshold, not Otsu,** for the water map: the same rule every month.
- **Test on a whole lake the model never saw (Puzhal).** Neighbouring squares of one image
  look almost the same, so a random train/test split would leak answers. Splitting by lake
  is the strictest test and matches the app's "request a new lake" goal.

## Known limitations

- 10 m pixels: ponds and channels only a few pixels wide are hard; shorelines are mixed pixels.
- Some roofs and shadows score like water in the simple water map (the U-Net should fix this).
- Monsoon months can be almost fully cloudy; some months rest on a single clear image.
- One year shows seasonal change only; lasting change needs several years.

## Setup

Needs [uv](https://docs.astral.sh/uv/) (it installs Python 3.11 for this project).

```powershell
uv sync
```

## Run

Each lake is one GeoJSON box in `config/lakes/` (`chembarambakkam` is the default).
Every command takes `--lake <name>`, and outputs go to `data/<kind>/<lake>/`.
To add a lake, add a GeoJSON file.

Search images over a lake:

```powershell
uv run python -m pipeline.search_scenes --lake puzhal
```

Build monthly cloud-free images (about 1 min per month; `--start`/`--end` for some months only):

```powershell
uv run python -m pipeline.composites --lake puzhal
```

All months in one picture:

```powershell
uv run python -m pipeline.monthly_grid --lake puzhal
```

Water map, area per month, and charts:

```powershell
uv run python -m models.mndwi_baseline --lake puzhal
```

```powershell
uv run python -m models.baseline_charts --lake puzhal
```

Cut every lake's monthly images into 128 x 128 px squares for labelling (train/test by lake):

```powershell
uv run python -m labeling.export_patches
```

## Labelling

200 squares (25 places per lake, March and August) are labelled by hand in QGIS, with water
pre-drawn from the water map. The labels are published in `labels/` (one GeoPackage per lake,
plus a QGIS project and `queue.csv`). How to label: [labeling/GUIDE.md](labeling/GUIDE.md).

```powershell
uv run python -m labeling.progress
```

```powershell
uv run python -m labeling.rasterize_labels
```

## Tests

No downloads needed:

```powershell
uv run pytest
```

## Layout

| Folder      | What's in it                                          |
|-------------|-------------------------------------------------------|
| `config/`   | Lake boxes (GeoJSON) and settings                     |
| `pipeline/` | Finding and loading images, cloud mask, monthly images |
| `models/`   | Water maps: the simple baseline now, the U-Net later  |
| `labeling/` | Cutting images into squares, labelling tools and guide |
| `labels/`   | Hand-made labels (shapes), QGIS projects, label queue |
| `tests/`    | Tests                                                 |
| `assets/`   | Images used in this README                            |
| `data/`     | Downloaded and generated images (not in git)          |

## Data

Contains modified Copernicus Sentinel data (2024), accessed through
[Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/).
