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
Months seen less than `min_seen` (cloud hiding part of the box) are left out: hidden water
would look like missing water.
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


def lake_story(monthly: list[dict], before: list[str], after: list[str],
               min_seen: float = MIN_SEEN, low: float = 0.25, high: float = 0.75) -> list[str]:
    good = sorted((r for r in monthly if r["seen"] >= min_seen), key=lambda r: r["month"])
    if len(good) < 6:
        return ["Too few clear months to describe this lake over time."]
    full = float(np.percentile([r["water_ha"] for r in good], 90))
    if full < 1:
        return ["Almost no water was seen in this box."]
    story = [f"Full size: about {ha(full)} of water."]

    i = min(range(len(good)), key=lambda k: good[k]["water_ha"])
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
        if back and no_gap(good[end]["month"], back["month"]):
            story.append(f"Back above three quarters of full size by {month_name(back['month'])}.")
        elif back:
            story.append("Next seen above three quarters of full size in "
                         f"{month_name(back['month'])}; the years in between were not measured.")
        else:
            story.append("It was not back to three quarters of full size by the last clear "
                         f"month ({month_name(good[-1]['month'])}).")

    typical = {}
    for period, years in (("before", before), ("after", after)):
        areas = [r["water_ha"] for r in good if r["month"][:4] in years]
        if areas:
            typical[period] = float(np.median(areas))
    if len(typical) == 2:
        b, a = typical["before"], typical["after"]
        change = (a - b) / b if b else 0.0
        trend = ("about the same" if abs(change) < 0.05
                 else f"{change:.0%} more" if change > 0 else f"{-change:.0%} less")
        story.append(f"Typical month: {ha(b)} in {'-'.join(before)}, {ha(a)} in "
                     f"{'-'.join(after)} ({trend}).")

    total = 12 * (len(before) + len(after))
    story.append(f"Based on {len(good)} clearly seen months out of {total}; months hidden by "
                 "cloud are left out.")
    return story
