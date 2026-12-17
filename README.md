# OrbitWatch

[![tests](https://github.com/juzerwithaz/orbit-watch/actions/workflows/tests.yml/badge.svg)](https://github.com/juzerwithaz/orbit-watch/actions/workflows/tests.yml)

Find where lakes have **lost or gained water** over the years, from free satellite data.
Search for any lake, draw a box, and OrbitWatch maps what changed and plays the lake month by
month: from **photos (Sentinel-2)** when the sky was clear, and from **radar (Sentinel-1), which
sees through cloud,** when it wasn't.

![Puzhal lake drying up in 2019 and filling again, month by month](assets/puzhal_timelapse.webp)
*Puzhal, Chennai, 2019 to 2020: nearly dry in the June 2019 water crisis, full again by December.
October and November were hidden by monsoon cloud; radar shows the lake filling up.*

> OrbitWatch only reports a **detected change**. It does not say why water changed (rain,
> drought, construction) or whether anything is legal: that needs official records.

![Lake Mead in the web app: the red and orange "bathtub ring" is shore that dried out](assets/app_lake_mead.jpg)
*Lake Mead (USA), 2019–2020 vs 2023–2024. Light blue: water in both periods. Red: usually
water before, rarely now. Orange: water at least 30 points less often. The lake's level fell,
and the ring of dried-out shore shows up all around it.*

## What it does

- **Map of change** for each lake: lost water, drier, new water, wetter, permanent water,
  with hectares for each, on a satellite or street map.
- **"How often water" layers** for each period, and click anywhere to see that spot's numbers.
- **Play through time**: press play, or drag along the water chart, and the map shows each month from
  2019 to 2024 with its shoreline drawn in. A strip under the chart says whether a month was
  measured in a clear photo or by radar.
- **Driest and fullest month** side by side, as satellite photos. Click one to see it on the map.
- **The lake's story**: a few sentences written from those months by fixed rules, e.g. Puzhal: *"Lowest water seen: June 2019, 19 ha (1% of full size).
  Back above three quarters of full size by December 2019."* Below it, a short background from
  the lake's Wikipedia article, labelled as Wikipedia's text.
- **Add a lake**: search a place by name (the box is drawn for you) or draw one by hand,
  pick the years, and a background worker processes it. A timer shows how long it has run.
- **One-command setup** with Docker, or run it directly with Python.

| Bellandur (Bengaluru): how often each spot was water, 2023–24 | Add a lake: search, box drawn for you |
|---|---|
| ![Bellandur water frequency](assets/app_bellandur_frequency.jpg) | ![Requesting Hussain Sagar](assets/app_request.jpg) |

| June 2019: a clear photo of a nearly dry lake | November 2019: radar, through the monsoon cloud |
|---|---|
| ![Puzhal in June 2019](assets/app_puzhal_photo.jpg) | ![Puzhal in November 2019](assets/app_puzhal_radar.jpg) |

![The lake gallery](assets/app_lakes.jpg)
*All processed lakes, each with its latest clear photo.*

## How it works

1. **Find images.** Search Microsoft Planetary Computer's free copy of ESA's Sentinel-2
   archive for every image over the box (no account needed). 8 files download at once.
2. **Hide clouds.** Each image has a layer that labels every pixel (cloud, shadow, water,
   plants...). Clouds, shadows and thin cirrus are blanked out, plus a 30 m margin.
3. **One clean image per month.** Convert raw values to real reflectance, then take the
   **median** of all clear looks in the month for every pixel. Months that are mostly cloud
   are flagged and skipped.
4. **Water or not, each month.** The water index MNDWI = (green − SWIR) / (green + SWIR).
   Water absorbs shortwave infrared, so it scores above 0; land scores below.
5. **How often water.** For each pixel: water months ÷ clear months, in an early period
   (default 2019–2020) and a recent one (2023–2024). Whole periods, not single dates, so the
   seasons (monsoon high, summer low) and one odd month cancel out.
6. **What changed.** Compare the two frequencies:

   | Class | Rule |
   |---|---|
   | lost water | water in ≥ 75 % of months before, ≤ 25 % after |
   | new water | the reverse |
   | permanent water | ≥ 75 % in both periods |
   | drier / wetter | otherwise, a fall / rise of at least 30 points |
   | permanent water (too) | otherwise, ≥ 50 % in both periods and ≥ 75 % in one |

   Blobs smaller than 10 pixels (0.1 ha) are dropped as noise. Dark roofs can pass the water
   test, so on pixels ESA WorldCover calls built-up, gains are ignored; losses never are.
7. **Radar for the months in the dark.** Radar sends its own microwaves, so cloud doesn't matter.
   Still water reflects the pulse away like a mirror and looks dark; land scatters it back.
   How dark depends on the lake, so nothing is typed in by hand:
   - the lake's own clear photos teach the rule (a linear discriminant on the two radar channels)
   - the rule is tested on **years it has never seen**, against the photos of those years
   - only if the typical error is under 10 % of the lake's full size is radar used at all
8. **Radar checks the photos too.** If radar and the months on both sides all contradict a photo,
   the photo is dropped and the story says so.

![Lake Mead: water frequency before and after, and the change map](assets/change_lake_mead.png)

## Results

| Lake | Lost | Drier | New | Wetter | Permanent | What happened |
|---|---|---|---|---|---|---|
| Lake Mead, USA | 262 ha | 322 ha | 0.7 ha | 17 ha | 7,436 ha | Water level fell: a ring of dried-out shore |
| Chembarambakkam, Chennai | 0 | 4 ha | 305 ha | 1,446 ha | 316 ha | Low in the 2019 drought, full again by 2023 |
| Bellandur, Bengaluru | 0 | 17 ha | 2.6 ha | 59 ha | 40 ha | Ponds that hold water only part of the year |
| Puzhal, Chennai | 0.4 ha | 5.7 ha | 17 ha | 1,281 ha | 624 ha | Almost dry in mid-2019 (19 ha in June), full again by December |
| Vihar, Mumbai | 0 | 0.4 ha | 0 | 0 | 396 ha | Protected reservoir in a national park: nothing changed |
| Lake Nakuru, Kenya | 0 | 10 ha | 40 ha | 449 ha | 5,843 ha | A little bigger: the typical month holds 6 % more water |

Each lake tests one case, chosen because the answer was known beforehand: Lake Mead "lost
water" (it shrank), Chembarambakkam and Puzhal "new / wetter" (both nearly dried up in 2019
and refilled), Bellandur "partial" (seasonal ponds), and Vihar "no false alarms" (a stable,
protected lake). All came out the right way round.

**How good is the water map?** Tested against hand-drawn labels on a lake never used for
tuning: about **96 % of real water is found**, and water vs not-water scores a mean IoU of
**0.89**, as high as two human labellings agree with each other. Against an independent map
(ESA WorldCover 2020, made with a different method), five lakes on four continents agree at
**0.85–0.98 IoU**. Details and the two lakes that agree less, with reasons: [EVAL.md](EVAL.md).

**How good is the radar?** Measured on years it had never seen, its water area is typically
within **3–8 % of the lake's full size** on seven of eight lakes. On the eighth, the salt lake
Bumbunga, it is off by 28 %, so the app refuses to use it there. A blind test came for free: Lake
Mead has no photos here for 2021–2022, yet radar shows it shrinking from about 7,900 to
6,500–7,000 ha by late 2022, the year the lake really hit its record low. Table and weak spots:
[EVAL.md](EVAL.md).

## Things the data taught me

- **The second sensor caught the first one lying.** The app used to say Vihar's lowest water was
  128 ha in June 2020. Radar said 358 ha. The photo turned out to be thin cloud that the cloud mask
  had missed, covering two thirds of the lake. Chembarambakkam had one such photo too, and Nakuru
  two. But radar isn't simply "right": in the 2019 drought it took smooth, dry lake bed for water.
  So a photo is only overruled when radar **and** the neighbouring months disagree with it: a real
  drought lasts longer than one month, a cloud doesn't.
- **Every sensor has its own cloud.** For radar it's wind: waves scatter the pulse back, and windy
  water looks like land. Lake Mead "lost" 3,000 ha for single months that way. Such one-month dips
  now count as unknown.
- **A map can look right and still be wrong.** The first Lake Mead map showed the whole lake
  getting "wetter". The numbers said deep water was dry in winter 2019–20. The cause: images
  processed **before 2022 cut values below zero off** at the lowest storable number. Very
  dark, clear water in winter falls below zero after the atmosphere correction, so its green
  band was lost. Since 2022 those values are kept. Months where green sits at that floor now
  count as unknown, like a cloudy month: "wetter" went from 3,166 ha to 17 ha.
- **Ponds aren't always water.** Bellandur's ponds were water in only 35–65 % of months
  (at times dry, at times covered in water hyacinth), below the 75 % "usually water" line,
  so a first version drew nothing there. That's why the map has "wetter/drier" and the frequency layers.
- **Rules can leave gaps.** At Puzhal, patches that were water 65–74 % of months before and
  100 % after were neither "permanent" (under 75 % before) nor "wetter" (a rise under 30
  points), so they showed as holes in the middle of the lake. A last rule now counts "water
  at least half the time in both periods, and usually in one" as permanent.
- **Real reflectance first.** Since 2022, ESA also adds +1000 to every raw value. It's
  subtracted per image, by processing version, before any maths.
- **Speed was the network, not the laptop.** The worker used 71 % of one CPU core and
  0.9 MB/s: it was waiting on one file at a time from servers in Europe. Downloading 8 at
  once cut a month from 4.5 minutes to 1–1.5.

## Design decisions (and why)

- **Rules, not the neural network, for v1.** A U-Net trained on the rules' labels matched them
  on a fair test but didn't beat them ([EVAL.md](EVAL.md)). The rules need no GPU and are
  easy to explain. The U-Net code stays for when there are better labels.
- **Water frequency over two periods, not two dates.** One date is mostly about the season
  and the weather. Frequency (as in the JRC Global Surface Water dataset) is about lasting change.
- **Fixed threshold (MNDWI > 0), not one picked per image,** so a change in area means the
  water changed, not the rule.
- **Median, not average,** for monthly images: robust to clouds the mask misses.
- **SQLite, not Postgres.** One worker and a few jobs a day don't need a database server.
  All job code is in one file ([server/db.py](server/db.py)); several workers on several
  machines would be the time to move to Postgres.
- **A polled jobs table, not a message queue.** The API writes a row, the worker checks every
  few seconds and claims the oldest job in one SQL statement, so two workers can never take
  the same job. A stopped job goes back in the queue, and months already downloaded are skipped.
- **Place search through our own API.** OpenStreetMap's Nominatim asks every app to identify
  itself (which browsers can't) and to send at most 1 request per second; the API does both,
  and remembers repeated searches.
- **The lake's story is written by rules, not an AI.** Every sentence is a measurement, so it
  can't invent a fact or a cause: it says "lowest water seen", never "drought". Context such as
  *why* a lake dried up comes from Wikipedia, shown as Wikipedia's text with a link.
- **Wikipedia articles are checked, not just searched.** The title must name a water body and
  its map point must be within 50 km of the box: "Bellandur" is also a suburb next to the lake,
  and a search for Lake Mead also finds Lake Powell, 300 km away.

## Known limitations

- **Water under floating plants looks like land** to both satellites (e.g. water hyacinth).
- **Radar is weakest when a lake is nearly dry**: a smooth, dry or muddy lake bed looks like water
  to it. On windy days it sees too little water. So the "lowest water" is only ever claimed from a clear photo, and every lake shows its
  typical and its worst radar error.
- **The change map itself uses photos only.** Radar fills the water chart and the story.
- **10 m pixels**: ponds a few pixels wide and the edges of any lake are mixed pixels.
- **Box size is limited to 400 km²**, because each month is built in memory. Bigger areas
  would need to be processed in tiles.
- Monsoon months can be fully cloudy; a pixel needs at least 6 clear months per period.
- Change in **built-up and bare land** is not reported: those classes aren't reliable
  enough yet ([EVAL.md](EVAL.md)).

## Run it

### With Docker (easiest)

Needs [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```powershell
docker compose up --build
```

Open http://localhost:8000. The first build takes a few minutes. The app starts with five
example lakes, three of them (Puzhal, Vihar, Bellandur) with every monthly picture, so there's something to explore at
once; add your own with the search box. No account or API key is needed: the images, the
rooftop map and the place search are all free and open. A new lake takes a bit over an hour and
0.2–2 GB of disk, depending on its size. Results are kept in a Docker volume between runs;
`docker compose down -v` deletes them.

### Without Docker

Needs [uv](https://docs.astral.sh/uv/) (it installs Python 3.11) and Node.js.

```powershell
uv sync
```

```powershell
npm --prefix web ci
```

```powershell
npm --prefix web run build
```

Then start the API and the worker, each in its own terminal, and open http://localhost:8000:

```powershell
uv run uvicorn server.api:app
```

```powershell
uv run python -m server.worker
```

### From the command line

Process a lake without the web page (`--bbox` is west south east north, in degrees):

```powershell
uv run python -m pipeline.process_lake --name hussain_sagar --bbox 78.455 17.41 78.485 17.44
```

Re-run only the change step (no downloads), e.g. after changing a setting, then the radar step,
which adds radar to the new result and draws the monthly pictures:

```powershell
uv run python -m pipeline.change --lake hussain_sagar
```

```powershell
uv run python -m pipeline.radar --lake hussain_sagar
```

All settings (periods, thresholds, limits) are in [config/settings.toml](config/settings.toml).

### Tests

No downloads or internet needed:

```powershell
uv run pytest
```

GitHub runs the same tests and builds the web app after every push ([.github/workflows/tests.yml](.github/workflows/tests.yml)). It skips the two U-Net test files there, to avoid downloading PyTorch (2.5 GB).

## Layout

| Folder      | What's in it                                                       |
|-------------|--------------------------------------------------------------------|
| `pipeline/` | Finding and loading images, cloud mask, change, radar, monthly pictures |
| `server/`   | Web API, worker, jobs table, map pictures, place search, Wikipedia |
| `web/`      | The web app (React + MapLibre)                                     |
| `models/`   | Water maps: the simple rules and the U-Net, and how they're scored |
| `labeling/` | Tools and guide for hand-labelling test squares in QGIS           |
| `labels/`   | The hand-made labels                                               |
| `config/`   | Settings and the built-in lake boxes                               |
| `examples/` | Results for five lakes (17 MB), so a fresh copy has lakes to show |
| `tests/`    | Tests                                                              |
| `data/`     | Downloaded and generated images (not in git)                       |

## Earlier steps

Before change detection, the project built and tested the water map on four Chennai lakes:
cloud masking, monthly images, and a hand-labelled test set.

<details>
<summary>Cloud mask, monthly images and water area (Chembarambakkam, 2024)</summary>

**Cloud mask.** Left: original. Right: hidden pixels in magenta, the extra 30 m margin in cyan.

![Cloud mask before and after](assets/cloud_mask.jpg)

**Every month at a glance** (true colour + water index; blue = water, grey = no clear look).
July, September and December are too cloudy (monsoon).

![All months of 2024](assets/monthly_grid.jpg)

**Water area per month.** Hollow dots are cloudy months where the area is undercounted.

![Water area per month](assets/water_area.png)

**Why "MNDWI > 0".** The automatic Otsu threshold (orange) moves from month to month; the
fixed 0 (blue) doesn't.

![Water index histograms](assets/mndwi_histograms.png)

Labelling: 200 squares were labelled in QGIS, with water pre-drawn from the water map. How:
[labeling/GUIDE.md](labeling/GUIDE.md).

</details>

## Data

- Contains modified Copernicus Sentinel-1 and Sentinel-2 data (2019–2024), accessed through
  [Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/).
- Built-up areas: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data
  (2021) processed by ESA WorldCover consortium (CC BY 4.0).
- Place search: © OpenStreetMap contributors, via Nominatim.
- Lake background text: Wikipedia, under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
- Basemaps in the app: Esri World Imagery and OpenStreetMap.
