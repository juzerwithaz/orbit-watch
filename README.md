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

## Run

Search Sentinel-2 scenes over the area in `config/aoi.geojson`:

```powershell
uv run python -m pipeline.search_scenes
```

Build cloud-free monthly composites (GeoTIFFs + `summary.csv` in `data/composites/`, ~15 min):

```powershell
uv run python -m pipeline.composites
```

Draw all months (true colour + MNDWI water index) in one image, `data/previews/2024_monthly_grid.png`:

```powershell
uv run python -m pipeline.monthly_grid
```

Run the tests (no downloads needed):

```powershell
uv run pytest
```

## Layout

| Folder      | What's in it                                   |
|-------------|------------------------------------------------|
| `config/`   | Area of interest (GeoJSON) and settings        |
| `pipeline/` | Fetching scenes, cloud masks, monthly composites |
| `docs/`     | Learning log, evaluation, architecture notes   |
| `tests/`    | Tests                                          |
| `data/`     | Downloaded and generated rasters (not in git)  |
