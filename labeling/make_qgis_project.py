"""Build one ready-to-label QGIS project per lake: labels/<lake>.qgz.

Runs with QGIS's own Python (it needs the qgis library), not with uv:
  & "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" labeling/make_qgis_project.py

Each project has, top to bottom:
  squares            yellow outlines + position (r2_c2): what to label
  labels_2024_08     your shapes for August (hidden at start)
  labels_2024_03     your shapes for March
  Sentinel-2 2024-08 / 2024-03   our monthly images in true colour
  Google Satellite, Esri World Imagery   sharper reference imagery (needs internet)
"""

import sys
from pathlib import Path

from qgis.core import (
    Qgis, QgsApplication, QgsReferencedRectangle, QgsCategorizedSymbolRenderer, QgsContrastEnhancement,
    QgsCoordinateReferenceSystem, QgsDefaultValue, QgsEditorWidgetSetup, QgsFillSymbol,
    QgsMultiBandColorRenderer, QgsPalLayerSettings, QgsProject, QgsRasterLayer,
    QgsRendererCategory, QgsSnappingConfig, QgsTextFormat, QgsTolerance, QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
)
from qgis.PyQt.QtGui import QColor

ROOT = Path(__file__).resolve().parent.parent
MONTHS = ["2024-03", "2024-08"]
LAKES = ["chembarambakkam", "pallikaranai", "porur", "puzhal"]
# 4 "other" is what undrawn means; it's in the list so you can paint it OVER wrong
# auto shapes (the last-drawn shape wins) instead of deleting scraps one by one.
CLASSES = {1: ("water", "#257de0"), 2: ("sand / bare soil", "#f2a600"),
           3: ("built-up", "#ec4647"), 4: ("other (paint over mistakes)", "#9aa394")}
GOOGLE = ("type=xyz&zmin=0&zmax=20&url="
          "https://mt1.google.com/vt/lyrs%3Ds%26x%3D%7Bx%7D%26y%3D%7By%7D%26z%3D%7Bz%7D")
ESRI = ("type=xyz&zmin=0&zmax=19&url=https://server.arcgisonline.com/ArcGIS/rest/services/"
        "World_Imagery/MapServer/tile/%7Bz%7D/%7By%7D/%7Bx%7D")


def true_colour(path: Path, name: str) -> QgsRasterLayer:
    layer = QgsRasterLayer(str(path), name)
    # Bands in our files: 1 B02 blue, 2 B03 green, 3 B04 red -> show as red, green, blue.
    renderer = QgsMultiBandColorRenderer(layer.dataProvider(), 3, 2, 1)
    for setter, band in ((renderer.setRedContrastEnhancement, 3),
                         (renderer.setGreenContrastEnhancement, 2),
                         (renderer.setBlueContrastEnhancement, 1)):
        ce = QgsContrastEnhancement(layer.dataProvider().dataType(band))
        ce.setContrastEnhancementAlgorithm(QgsContrastEnhancement.StretchToMinimumMaximum)
        ce.setMinimumValue(0.0), ce.setMaximumValue(0.25)  # same fixed scale as our previews
        setter(ce)
    layer.setRenderer(renderer)
    return layer


def style_labels(layer: QgsVectorLayer) -> None:
    cats = []
    for value, (name, colour) in CLASSES.items():
        sym = QgsFillSymbol.createSimple({"color": colour, "outline_color": colour,
                                          "outline_width": "0.4"})
        sym.setOpacity(0.45)  # see the image through your shapes
        cats.append(QgsRendererCategory(value, sym, f"{value} {name}"))
    layer.setRenderer(QgsCategorizedSymbolRenderer("class", cats))
    # "class" becomes a dropdown when you finish drawing a shape.
    idx = layer.fields().indexOf("class")
    layer.setEditorWidgetSetup(idx, QgsEditorWidgetSetup(
        "ValueMap", {"map": {f"{v} {n}": v for v, (n, _) in CLASSES.items()}}))
    src_idx = layer.fields().indexOf("source")
    layer.setDefaultValueDefinition(src_idx, QgsDefaultValue("'manual'"))


def style_squares(layer: QgsVectorLayer) -> None:
    layer.renderer().setSymbol(QgsFillSymbol.createSimple(
        {"color": "0,0,0,0", "outline_color": "#ffd400", "outline_width": "0.8"}))
    pal = QgsPalLayerSettings()
    # Show "r2_c2": the end of the square's id, the same for March and August.
    pal.isExpression = True
    pal.fieldName = "regexp_substr(\"location_id\", 'r[0-9]+_c[0-9]+')"
    fmt = QgsTextFormat()
    fmt.setColor(QColor("#ffd400"))
    fmt.setSize(11)
    pal.setFormat(fmt)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    layer.setLabelsEnabled(True)


def build(label_set: str) -> Path:
    """label_set = a lake ("puzhal") or a lake's from-scratch set ("puzhal_scratch"): same images,
    different label file."""
    lake = label_set.removesuffix("_scratch")
    project = QgsProject.instance()
    project.clear()
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32644"))
    gpkg = ROOT / "labels" / f"{label_set}.gpkg"
    root = project.layerTreeRoot()

    # Added bottom-first; each addMapLayer puts the layer on top.
    for name, uri, visible in (("Esri World Imagery", ESRI, False),
                               ("Google Satellite", GOOGLE, True)):
        layer = QgsRasterLayer(uri, name, "wms")
        project.addMapLayer(layer)
        root.findLayer(layer.id()).setItemVisibilityChecked(visible)
    for month in reversed(MONTHS):
        layer = true_colour(ROOT / "data" / "composites" / lake / f"{month}.tif",
                            f"Sentinel-2 {month}")
        project.addMapLayer(layer)
        root.findLayer(layer.id()).setItemVisibilityChecked(False)
    for month in reversed(MONTHS):
        layer_id = "labels_" + month.replace("-", "_")
        layer = QgsVectorLayer(f"{gpkg}|layername={layer_id}", layer_id, "ogr")
        style_labels(layer)
        project.addMapLayer(layer)
        root.findLayer(layer.id()).setItemVisibilityChecked(month == MONTHS[0])
    squares = QgsVectorLayer(f"{gpkg}|layername=squares", "squares", "ogr")
    style_squares(squares)
    project.addMapLayer(squares)
    # Lock it: the squares are a guide, not something to draw on. Prevents drawing labels
    # into the wrong layer by accident.
    squares.setReadOnly(True)

    # Snap new corners to existing shape corners within 10 screen pixels: shared borders
    # line up without gaps.
    snap = project.snappingConfig()
    snap.setEnabled(True)
    snap.setMode(QgsSnappingConfig.AllLayers)
    snap.setTypeFlag(QgsSnappingConfig.VertexFlag | QgsSnappingConfig.SegmentFlag)
    snap.setTolerance(10)
    snap.setUnits(QgsTolerance.Pixels)
    project.setSnappingConfig(snap)

    project.viewSettings().setDefaultViewExtent(
        QgsReferencedRectangle(squares.extent(), squares.crs()))
    out = ROOT / "labels" / f"{label_set}.qgz"
    project.setFilePathStorage(Qgis.FilePathType.Relative)  # works wherever the repo lives
    project.write(str(out))
    return out


if __name__ == "__main__":
    app = QgsApplication([], False)  # False = no window
    app.initQgis()
    for lake in (sys.argv[1:] or LAKES):
        print("Saved", build(lake).relative_to(ROOT))
    app.exitQgis()
