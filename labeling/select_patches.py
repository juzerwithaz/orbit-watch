"""Pick which squares to label: a balanced, repeatable set of ~200.

Rules:
  - per lake, pick [labeling] locations_per_lake places that exist in BOTH months, so you
    label each place twice (second time is quick: same place, different season);
  - mix places by rough water share: mostly shoreline ("some water"), plus plain land and
    open water, so the model sees every kind of scene;
  - a fixed random seed, so the same places are picked every time;
  - the queue interleaves lakes, so if you stop early you still have a balanced set.

Writes labels/queue.csv (committed: it tracks what is labelled).

Run:  uv run python -m labeling.select_patches
"""

import csv
from collections import defaultdict

import numpy as np

from pipeline.config import ROOT, load_settings


def bucket(water_frac: float) -> str:
    if water_frac < 0.01:
        return "no_water"
    return "mostly_water" if water_frac >= 0.5 else "some_water"


def pick_locations(rows: list[dict], n: int, mix: dict, rng) -> list[str]:
    """Choose n location ids from one lake, following the mix as closely as available."""
    by_bucket = defaultdict(list)
    for loc, frac in sorted({(r["location_id"], float(r["water_frac_baseline"]))
                             for r in rows if r["month"] == rows[0]["month"]}):
        by_bucket[bucket(frac)].append(loc)
    chosen = []
    for name, share in mix.items():
        pool = by_bucket[name]
        k = min(round(n * share), len(pool))
        chosen += list(rng.choice(pool, size=k, replace=False))
    # Top up from whatever is left if a bucket was too small.
    rest = [loc for b in by_bucket.values() for loc in b if loc not in chosen]
    if len(chosen) < n and rest:
        chosen += list(rng.choice(rest, size=min(n - len(chosen), len(rest)), replace=False))
    return chosen


def build_queue(index_rows: list[dict], settings: dict) -> list[dict]:
    cfg = settings["labeling"]
    rng = np.random.default_rng(cfg["seed"])
    exported = [r for r in index_rows if r["exported"] == "True"]
    months = settings["patches"]["months"]

    per_lake = {}
    for lake in sorted({r["lake"] for r in exported}):
        rows = [r for r in exported if r["lake"] == lake]
        # keep only places exported in every month
        locs_all = {loc for loc in {r["location_id"] for r in rows}
                    if all(any(r["location_id"] == loc and r["month"] == m for r in rows)
                           for m in months)}
        rows = [r for r in rows if r["location_id"] in locs_all]
        locs = pick_locations(rows, cfg["locations_per_lake"], cfg["mix"], rng)
        lookup = {(r["location_id"], r["month"]): r for r in rows}
        per_lake[lake] = [lookup[(loc, m)] for loc in locs for m in months]

    # Interleave lakes: one place (both months) from each lake in turn.
    queue, i = [], 0
    while any(per_lake.values()):
        for lake in list(per_lake):
            take = per_lake[lake][: len(months)]
            per_lake[lake] = per_lake[lake][len(months):]
            for r in take:
                i += 1
                queue.append({"order": i, "patch_id": r["patch_id"], "lake": r["lake"],
                              "month": r["month"], "split": r["split"],
                              "kind": bucket(float(r["water_frac_baseline"])),
                              "status": "todo"})
    return queue


def main() -> None:
    settings = load_settings()
    with open(ROOT / settings["patches"]["out_dir"] / "index.csv") as f:
        index_rows = list(csv.DictReader(f))
    queue = build_queue(index_rows, settings)

    out = ROOT / "labels" / "queue.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=queue[0].keys())
        writer.writeheader()
        writer.writerows(queue)

    counts = defaultdict(int)
    for q in queue:
        counts[(q["lake"], q["split"], q["kind"])] += 1
    print(f"{'lake':<17}{'split':<7}{'some':>6}{'none':>6}{'mostly':>8}")
    for lake in sorted({q["lake"] for q in queue}):
        split = next(q["split"] for q in queue if q["lake"] == lake)
        c = [counts[(lake, split, k)] for k in ("some_water", "no_water", "mostly_water")]
        print(f"{lake:<17}{split:<7}{c[0]:>6}{c[1]:>6}{c[2]:>8}")
    print(f"\n{len(queue)} squares to label -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
