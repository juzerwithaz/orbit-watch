# Labelling guide

You label 200 squares of 128 x 128 pixels (1.28 km each): 25 places per lake, each in
March and August 2024. Each place needs about 3-5 minutes. The queue mixes lakes, so if you
stop early you still have a balanced set.

## The classes

| Code | Class | What counts | Colour in QGIS |
|---|---|---|---|
| 1 | water | open water: lake, pond, river, canal, flooded ground | blue |
| 2 | sand / bare soil | exposed lake bed, mud, dry earth, sand, quarries, cleared land | yellow |
| 3 | built-up | buildings, roofs, roads, paved yards, landfill | red |
| 4 | other | plants, trees, fields, grass, reeds, water hyacinth: **anything you don't draw** | (none) |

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
   e.g. `1  chembarambakkam_2024-03_r2_c2` = the square marked **r2_c2** in the
   Chembarambakkam project, **March** layer.
2. In QGIS, zoom to the yellow square with that label. Turn on the layer for that month
   (`labels_2024_03` for March) and turn the other month's labels off.
3. Select that labels layer and click the **pencil** (Toggle Editing).
4. **Fix the pre-drawn water** (blue): it comes from the simple water map, so it has
   mistakes. Delete shapes on roofs or shadows (*Select Features*, then Delete). Reshape
   bad edges with the *Vertex Tool*.
5. **Draw what's missing**: *Add Polygon Feature*, click corners, right-click to finish, and
   pick the class in the dropdown. Draw sand/bare soil and built-up areas; skip plants.
   Shapes may overlap: what you drew last wins.
6. Only what's **inside the yellow square** counts. Shapes can stick out a bit; that's fine.
7. Save edits (pencil again, then *Save*). Mark it done:
   ```powershell
   uv run python -m labeling.progress --done chembarambakkam_2024-03_r2_c2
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
- `labels/queue.csv`: the 200 squares, in order, with todo/done.
