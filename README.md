# OrbitWatch

Watches lakes and water bodies from space with free Sentinel-2 images, and shows
**detected changes** (for example, water turning into built-up land) on a map.

OrbitWatch only reports *detected change*. It does not decide whether anything is
legal or illegal: that needs official land and lease records.

## Setup

Needs [uv](https://docs.astral.sh/uv/) (it installs Python 3.11 for this project).

```powershell
uv sync
```

## Lakes

Each lake is one GeoJSON box in `config/lakes/`: `chembarambakkam` (default), `puzhal`,
`pallikaranai`, `porur`. Every command below takes `--lake <name>`; outputs go to
`data/<kind>/<lake>/`. To add a lake, add a GeoJSON file.

## Run

Search Sentinel-2 scenes over a lake:

```powershell
uv run python -m pipeline.search_scenes --lake puzhal
```

Build cloud-free monthly composites (~1 min per month; `--start`/`--end` to build only some months):

```powershell
uv run python -m pipeline.composites --lake puzhal
```

Draw all months (true colour + water index) in one image:

```powershell
uv run python -m pipeline.monthly_grid --lake puzhal
```

Water map without machine learning (water index above 0), lake area per month, and charts:

```powershell
uv run python -m models.mndwi_baseline --lake puzhal
```

```powershell
uv run python -m models.baseline_charts --lake puzhal
```

Run the tests (no downloads needed):

```powershell
uv run pytest
```

## Layout

| Folder      | What's in it                                   |
|-------------|------------------------------------------------|
| `config/`   | Lake boxes (GeoJSON) and settings              |
| `pipeline/` | Fetching scenes, cloud masks, monthly composites |
| `models/`   | Water maps: the no-ML baseline, later the U-Net |
| `tests/`    | Tests                                          |
| `data/`     | Downloaded and generated rasters (not in git)  |
