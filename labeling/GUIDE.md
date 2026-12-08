# Labelling guide

Training lakes are labelled **automatically** by rules (`labeling/auto_labels.py`): no hand
work. Only the **test lake, Puzhal**, is checked by hand: 25 places x 2 months = 50 squares
of 128 x 128 pixels (1.28 km each), each already filled with the automatic shapes. You only
fix what's wrong: about 3-5 minutes per square.

## The classes

| Code | Class | What counts | Colour in QGIS |
|---|---|---|---|
| 1 | water | open water: lake, pond, river, canal, flooded ground | blue |
| 2 | sand / bare soil | exposed lake bed, mud, dry earth, sand, quarries, cleared land | yellow |
| 3 | built-up | buildings, roofs, roads, paved yards, landfill | red |
| 4 | other | plants, trees, fields, grass, reeds, water hyacinth: **anything you don't draw** | grey (only where you paint over mistakes) |

Rules of thumb:
- **Label what the 10 m pixel mostly is.** Don't chase details smaller than a pixel.
- **Plants on water** (reeds, water hyacinth): leave as *other*. We label what you see
  from above.
- **When unsure, look at both** the Sentinel-2 layer (what the model sees) and Google
  Satellite (sharper, but may be from a different date). The Sentinel-2 month wins:
  if Google shows water but Sentinel-2 March shows dry bed, label the dry bed.

## Setup (once)

1. QGIS LTR 3.44 is installed. Open `labels/<lake>.qgz` (double-click).
2. Layers, top to bottom: `squares` (yellow, labelled with their position like `r2_c2`), `labels_2024_08`,
   `labels_2024_03`, the two Sentinel-2 months, Google Satellite, Esri World Imagery.

## For each square

1. See what's next:
   ```powershell
   uv run python -m labeling.progress
   ```
   e.g. `7  puzhal_2024-03_r1_c5` = the square marked **r1_c5** in the
   Puzhal project, **March** layer.
2. In QGIS, zoom to the yellow square with that label. Turn on the layer for that month
   (`labels_2024_03` for March) and turn the other month's labels off.
3. Select that labels layer and click the **pencil** (Toggle Editing).
4. **Look, don't chase scraps.** Compare the coloured shapes with the Sentinel-2 image of
   that month. Ignore small scraps that are roughly right; fix whole areas that are wrong.
5. **Paint over mistakes**: *Add Polygon Feature*, draw one shape around the wrong area,
   right-click to finish, and pick the right class. What you draw last wins, so:
   - green field shown as sand -> paint **4 other** over it;
   - village missed or patchy -> paint **3 built-up** over it;
   - industrial yard shown as sand -> paint **3 built-up**;
   - reeds/plants shown as water -> paint **4 other**.
   Deleting a single big wrong shape (*Select Features*, Delete) is fine too.
6. Only what's **inside the yellow square** counts. Shapes can stick out a bit; that's fine.
7. Save edits (pencil again, then *Save*). Mark it done:
   ```powershell
   uv run python -m labeling.progress --done puzhal_2024-03_r1_c5
   ```
8. The next item is usually the same place in August: switch to `labels_2024_08` and the
   Sentinel-2 2024-08 layer. Most shapes look similar, but water edges and fields change.

## Turning shapes into training labels

```powershell
uv run python -m labeling.rasterize_labels
```

This makes one label image per done square in `data/labels/masks/`.

## Files

- `labels/<lake>.gpkg`: your shapes (committed to git: back up by committing often).
- `labels/<lake>.qgz`: the QGIS project for that lake.
- `labels/queue.csv`: the squares, in order. Status: `todo` (check by hand), `done`
  (checked), `auto` (training lake, automatic labels used as they are).

## From-scratch test squares (fair test)

The main Puzhal labels started from the automatic shapes, so they lean towards the rules.
12 squares (6 places x 2 months) are drawn **from scratch** on empty layers, so neither the
rules nor the model gets a head start.

- Open `labels/puzhal_scratch.qgz`. The label layers are empty: no automatic shapes.
- Don't open the other Puzhal project while drawing, and don't copy from memory: label what
  the Sentinel-2 image of that month shows (Google for telling roofs from bare ground).
- Draw water, sand / bare soil and built-up; leave plants undrawn (= other).
- Progress and marking done:
  ```powershell
  uv run python -m labeling.progress --scratch
  uv run python -m labeling.progress --scratch --done puzhal_2024-03_r3_c1
  ```
