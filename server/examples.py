"""Ready-made example lakes, so a fresh copy of the app isn't empty.

The downloaded images are far too big for git (GBs), but the RESULTS are tiny (~2 MB for
three lakes). examples/<lake>/ holds those results; when the API starts, each example that
isn't in the results folder yet is copied there. From then on it is a normal lake: it can
be viewed, clicked and even re-processed (the worker downloads its images first).

A lake that already has results is never overwritten, so your own runs always win.
"""

import shutil

from pipeline.config import ROOT, lake_file

RESULT_FILES = ("summary.json", "change.tif", "frequency_before.tif", "frequency_after.tif",
                "change_map.png")


def install_examples(settings: dict) -> list[str]:
    """Copy missing example lakes into place. Returns the names copied."""
    source = settings["server"].get("examples_dir", "")
    if not source:  # "" = off (tests use this)
        return []
    source = ROOT / source
    change_dir = ROOT / settings["change"]["out_dir"]
    installed = []
    for folder in sorted(p for p in source.glob("*") if p.is_dir()):
        name, target = folder.name, change_dir / folder.name
        if (target / "summary.json").exists():
            continue
        target.mkdir(parents=True, exist_ok=True)
        for file in RESULT_FILES:
            shutil.copy2(folder / file, target / file)
        if (folder / "frames").exists():  # the monthly pictures
            shutil.copytree(folder / "frames", target / "frames", dirs_exist_ok=True)
        # The lake's box, unless it's a built-in lake (config/lakes) or already known.
        box = folder / "box.geojson"
        if box.exists() and not lake_file(settings, name).exists():
            dest = ROOT / settings["area"]["requested_dir"] / f"{name}.geojson"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(box, dest)
        installed.append(name)
    return installed
