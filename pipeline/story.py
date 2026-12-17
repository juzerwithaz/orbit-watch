"""A lake's story in plain sentences, written by fixed rules from its monthly water areas
(the "monthly" list in summary.json, see pipeline/change.py: monthly_water).

Only facts we measured: how much water, when, compared with the lake's full size. Never a
cause (drought, dam release, building): satellites can't see why, so the sentences say
"lowest water seen", not "drought".

  full size     the 90th percentile of the monthly areas: "nearly the biggest it gets",
                without letting one flooded month set the bar
  low           below `low` (a quarter) of full size
  back          at least `high` (three quarters) of full size again
  typical       the median month of each period, to compare before with after
Months seen less than `min_seen` (cloud hiding part of the lake) are not trusted: hidden water
would look like missing water. If radar proved good enough for the lake, its area fills those
months and the years between the two periods; otherwise they stay empty (see timeline()).
"""

import calendar

import numpy as np

MIN_SEEN = 0.95  # default; config/settings.toml [story] min_seen


def month_name(month: str) -> str:
    """'2019-06' -> 'June 2019'."""
    year, m = month.split("-")
    return f"{calendar.month_name[int(m)]} {year}"


def ha(value: float) -> str:
    return f"{value:,.0f} ha" if value >= 10 else f"{value:.1f} ha"


def no_gap(a: str, b: str) -> bool:
    """True if months a and b (a first) are at most a year apart. Further apart means years
    we never downloaded lie between them (e.g. 2021-2022), so nothing is known in between."""
    ya, ma = map(int, a.split("-"))
    yb, mb = map(int, b.split("-"))
    return (yb - ya) * 12 + (mb - ma) <= 12


def low_spell(good: list[dict], lowest: int, limit: float) -> tuple[int, int]:
    """First and last index of the run of months below `limit` around the lowest month.
    The run stops at a gap of unmeasured years."""
    start = end = lowest
    while (start > 0 and good[start - 1]["water_ha"] < limit
           and no_gap(good[start - 1]["month"], good[start]["month"])):
        start -= 1
    while (end < len(good) - 1 and good[end + 1]["water_ha"] < limit
           and no_gap(good[end]["month"], good[end + 1]["month"])):
        end += 1
    return start, end


DISAGREE = 4  # "by a lot" = four times the lake's own typical radar error


def timeline(summary: dict, min_seen: float = MIN_SEEN) -> list[dict]:
    """A lake's summary.json -> one row per month: {"month", "water_ha", "source"}.
    source: "photo" = measured in a clear optical image (always preferred), "radar" = measured
    by radar, None = not known (water_ha is None too).

    Radar also checks the photos. Thin cloud the mask missed makes a lake seem to vanish for
    one month. Such a photo is overruled only if radar AND the months on both sides contradict
    it, by a lot and in the same direction. Radar alone is not enough: a dry, smooth lake bed
    can look like water to it, so a real drought (which lasts) must win. The overruled row
    keeps the photo's number as "photo_ha".

    Wind is radar's own cloud: waves scatter the pulse back, so water looks like land. A radar
    area far below the months on both sides is therefore "not known"."""
    photo = {r["month"]: r["water_ha"] for r in summary["monthly"] if r["seen"] >= min_seen}
    result = summary.get("radar") or {}
    radar = {r["month"]: r["water_ha"] for r in result["monthly"]} if result.get("used") else {}
    years = sorted(int(y) for y in summary["before"] + summary["after"])
    if radar:
        years = range(years[0], years[-1] + 1)  # radar also covers the years in between
    rows = []
    for month in (f"{y}-{m:02d}" for y in years for m in range(1, 13)):
        source = "photo" if month in photo else "radar" if month in radar else None
        rows.append({"month": month, "water_ha": photo.get(month, radar.get(month)),
                     "source": source})
    if radar and photo:
        full = float(np.percentile(list(photo.values()), 90))
        limit = DISAGREE * result["error"] * full
        for left, row, right in zip(rows, rows[1:], rows[2:]):
            if None in (left["source"], row["source"], right["source"]):
                continue
            mine, around = row["water_ha"], [left["water_ha"], right["water_ha"]]
            if row["source"] == "radar":
                if min(around) - mine > limit:
                    row |= {"water_ha": None, "source": None}
                continue
            others = [radar.get(row["month"], mine), *around]
            if min(others) - mine > limit or mine - max(others) > limit:
                row |= {"water_ha": others[0], "source": "radar", "photo_ha": mine}
    return rows


def key_figures(rows: list[dict], before: list[str], after: list[str]) -> dict | None:
    """The lake in three numbers: full size, and the typical month of each period (None if no
    month of it is known). None for the whole lake if it can't be described."""
    clear = [r["water_ha"] for r in rows if r["source"] == "photo"]
    full = float(np.percentile(clear, 90)) if len(clear) >= 6 else 0.0
    if full < 1:
        return None

    def typical(years):
        areas = [r["water_ha"] for r in rows if r["source"] and r["month"][:4] in years]
        return float(np.median(areas)) if areas else None

    return {"full_ha": full, "before_ha": typical(before), "after_ha": typical(after)}


def lake_story(rows: list[dict], before: list[str], after: list[str],
               low: float = 0.25, high: float = 0.75, radar_error: float = 0.0) -> list[str]:
    """rows: from timeline(). radar_error: its typical error as a share of full size."""
    good = [r for r in rows if r["source"]]
    clear = [r for r in good if r["source"] == "photo"]
    if len(clear) < 6:
        return ["Too few clear months to describe this lake over time."]
    figures = key_figures(rows, before, after)
    if not figures:
        return ["Almost no water was seen in this box."]
    full = figures["full_ha"]
    story = [f"Full size: about {ha(full)} of water."]

    # Radar is off by a few percent of full size: too rough to name the driest month.
    i = good.index(min(clear, key=lambda r: r["water_ha"]))
    low_month = good[i]
    story.append(f"Lowest water seen: {month_name(low_month['month'])}, "
                 f"{ha(low_month['water_ha'])} ({low_month['water_ha'] / full:.0%} of full size).")

    if low_month["water_ha"] < low * full:
        start, end = low_spell(good, i, low * full)
        if start == end:
            story.append(f"Below a quarter of full size only in {month_name(good[i]['month'])}.")
        else:
            story.append(f"Below a quarter of full size from {month_name(good[start]['month'])} "
                         f"to {month_name(good[end]['month'])}.")
        back = next((r for r in good[end + 1:] if r["water_ha"] >= high * full), None)
        path = [r["month"] for r in good[end:] if back and r["month"] <= back["month"]]
        if back and all(no_gap(a, b) for a, b in zip(path, path[1:])):
            story.append(f"Back above three quarters of full size by {month_name(back['month'])}.")
        elif back:
            story.append("Next seen above three quarters of full size in "
                         f"{month_name(back['month'])}; the years in between were not measured.")
        else:
            story.append("It was not back to three quarters of full size by the last clear "
                         f"month ({month_name(good[-1]['month'])}).")

    b, a = figures["before_ha"], figures["after_ha"]
    if None not in (b, a):
        change = (a - b) / b if b else 0.0
        trend = ("about the same" if abs(change) < 0.05
                 else f"{change:.0%} more" if change > 0 else f"{-change:.0%} less")
        story.append(f"Typical month: {ha(b)} in {'-'.join(before)}, {ha(a)} in "
                     f"{'-'.join(after)} ({trend}).")

    story += [f"The photo of {month_name(r['month'])} is not used: it showed {ha(r['photo_ha'])}, "
              f"but radar showed {ha(r['water_ha'])} and the months around it agree with radar."
              for r in good if "photo_ha" in r]

    if len(good) > len(clear):
        story.append(f"Based on {len(clear)} months seen clearly in images and "
                     f"{len(good) - len(clear)} measured by radar (typical radar error: "
                     f"{radar_error:.0%} of full size).")
    else:
        story.append(f"Based on {len(clear)} clearly seen months out of {len(rows)}; months "
                     "hidden by cloud are left out.")
    return story
