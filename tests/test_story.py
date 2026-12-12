from pipeline.story import lake_story, month_name, no_gap

BEFORE, AFTER = ["2019", "2020"], ["2023", "2024"]


def months(years):
    return [f"{y}-{m:02d}" for y in years for m in range(1, 13)]


def series(areas: dict, default=1000.0, seen=1.0):
    """Every month of both periods at `default` ha, except the ones given."""
    return [{"month": m, "water_ha": areas.get(m, default), "seen": seen}
            for m in months(BEFORE + AFTER)]


def test_month_name_and_gap():
    assert month_name("2019-06") == "June 2019"
    assert no_gap("2019-06", "2020-06") and not no_gap("2020-10", "2023-01")


def test_a_lake_that_nearly_dried_up_and_refilled():
    low = {"2019-05": 200, "2019-06": 10, "2019-07": 100, "2019-08": 400, "2019-09": 600}
    story = lake_story(series(low), BEFORE, AFTER)
    assert story[0] == "Full size: about 1,000 ha of water."
    assert story[1] == "Lowest water seen: June 2019, 10 ha (1% of full size)."
    assert story[2] == "Below a quarter of full size from May 2019 to July 2019."
    # August (400) and September (600) are still under three quarters (750): October is back
    assert story[3] == "Back above three quarters of full size by October 2019."


def test_no_recovery_claim_across_years_we_never_measured():
    low = {m: 50.0 for m in months(["2020"])}  # low all of 2020, normal again in 2023
    story = lake_story(series(low), BEFORE, AFTER)
    assert "Below a quarter of full size from January 2020 to December 2020." in story
    assert ("Next seen above three quarters of full size in January 2023; "
            "the years in between were not measured.") in story


def test_cloudy_months_are_left_out():
    rows = series({"2019-06": 10})
    rows[5]["seen"] = 0.6  # June 2019 mostly hidden: its low area is not trusted
    story = lake_story(rows, BEFORE, AFTER)
    assert not any("June 2019" in line for line in story)
    assert story[-1].startswith("Based on 47 clearly seen months out of 48")


def test_typical_month_compares_the_periods():
    more = {m: 1500.0 for m in months(AFTER)}
    assert "Typical month: 1,000 ha in 2019-2020, 1,500 ha in 2023-2024 (50% more)." in \
        lake_story(series(more), BEFORE, AFTER)
    assert any("(about the same)" in line for line in lake_story(series({}), BEFORE, AFTER))


def test_too_few_months_or_no_water():
    assert lake_story(series({}, seen=0.5), BEFORE, AFTER) == \
        ["Too few clear months to describe this lake over time."]
    assert lake_story(series({}, default=0.0), BEFORE, AFTER) == \
        ["Almost no water was seen in this box."]
