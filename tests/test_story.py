from pipeline.story import key_figures, lake_story, month_name, no_gap, timeline

BEFORE, AFTER = ["2019", "2020"], ["2023", "2024"]


def months(years):
    return [f"{y}-{m:02d}" for y in years for m in range(1, 13)]


def series(areas: dict, default=1000.0, seen=1.0):
    """The timeline of a lake at `default` ha every month of both periods, except the ones
    given. seen: 1.0 = every month clear; or a dict with the cloudy ones."""
    shares = seen if isinstance(seen, dict) else dict.fromkeys(months(BEFORE + AFTER), seen)
    return timeline({"before": BEFORE, "after": AFTER,
                     "monthly": [{"month": m, "water_ha": areas.get(m, default),
                                  "seen": shares.get(m, 1.0)} for m in months(BEFORE + AFTER)]}, 0.95)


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
    # June 2019 mostly hidden: its low area is not trusted
    story = lake_story(series({"2019-06": 10}, seen={"2019-06": 0.6}), BEFORE, AFTER)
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


def with_radar(areas: dict, radar: dict, used=True):
    """Clear months at 1,000 ha unless given, April to September always cloudy, and a radar
    area for every month from 2019 to 2024 (1,000 ha unless given)."""
    every = months([str(y) for y in range(2019, 2025)])
    return {"before": BEFORE, "after": AFTER,
            "monthly": [{"month": m, "water_ha": areas.get(m, 1000.0),
                         "seen": 0.4 if "04" <= m[5:] <= "09" else 1.0} for m in months(BEFORE + AFTER)],
            "radar": {"used": used, "error": 0.07, "tested_months": 24,
                      "monthly": [{"month": m, "water_ha": radar.get(m, 1000.0)} for m in every]}}


def test_timeline_prefers_clear_photos_and_fills_the_rest_with_radar():
    rows = timeline(with_radar({"2019-01": 900.0}, {"2019-01": 1.0, "2019-06": 300.0, "2019-07": 300.0}), 0.95)
    by_month = {r["month"]: r for r in rows}
    assert len(rows) == 72  # 2019-2024 without a hole: radar also covers 2021-2022
    assert by_month["2019-01"] == {"month": "2019-01", "water_ha": 900.0, "source": "photo"}
    assert by_month["2019-06"] == {"month": "2019-06", "water_ha": 300.0, "source": "radar"}
    assert by_month["2021-03"]["source"] == "radar"


def test_timeline_without_trusted_radar_shows_the_holes():
    rows = timeline(with_radar({}, {}, used=False), 0.95)
    assert len(rows) == 48  # only the years with images
    assert rows[5] == {"month": "2019-06", "water_ha": None, "source": None}


def test_story_follows_a_dry_spell_through_the_years_only_radar_saw():
    low = {m: 100.0 for m in ("2020-12", "2021-01", "2021-02")}
    story = lake_story(timeline(with_radar({"2020-12": 100.0}, low), 0.95), BEFORE, AFTER,
                       radar_error=0.07)
    assert "Below a quarter of full size from December 2020 to February 2021." in story
    assert "Back above three quarters of full size by March 2021." in story
    assert story[-1] == ("Based on 24 months seen clearly in images and 48 measured by radar "
                         "(typical radar error: 7% of full size).")


def test_the_lowest_water_is_only_claimed_from_a_clear_image():
    """Radar is off by a few percent of full size: too rough to name the driest month."""
    story = lake_story(timeline(with_radar({"2020-02": 60.0}, {"2020-02": 90.0, "2021-06": 5.0}), 0.95), BEFORE, AFTER,
                       radar_error=0.07)
    assert story[1] == "Lowest water seen: February 2020, 60 ha (6% of full size)."


def test_a_photo_that_radar_and_its_neighbours_contradict_is_not_used():
    """Thin cloud the mask missed (Vihar, June 2020): water seems to vanish for one month."""
    rows = timeline(with_radar({"2020-02": 100.0}, {"2020-02": 950.0}), 0.95)
    row = next(r for r in rows if r["month"] == "2020-02")
    assert row == {"month": "2020-02", "water_ha": 950.0, "source": "radar", "photo_ha": 100.0}
    story = lake_story(rows, BEFORE, AFTER, radar_error=0.07)
    assert not any("100 ha (" in line for line in story)  # not the "lowest water seen"
    assert ("The photo of February 2020 is not used: it showed 100 ha, but radar showed 950 ha "
            "and the months around it agree with radar.") in story


def test_a_real_drought_is_kept_even_if_radar_misses_it():
    """A smooth dry lake bed can look like water to radar; a drought lasts more than a month."""
    dry = {"2020-01": 120.0, "2020-02": 50.0, "2020-03": 110.0}
    rows = timeline(with_radar(dry, {}), 0.95)
    assert next(r for r in rows if r["month"] == "2020-02")["source"] == "photo"


def test_small_disagreements_are_normal():
    rows = timeline(with_radar({"2020-02": 850.0}, {}), 0.95)
    assert next(r for r in rows if r["month"] == "2020-02")["source"] == "photo"


def test_a_slow_recovery_that_radar_followed_is_not_called_unmeasured():
    """Bellandur: low in 2020, back only in 2022, with radar measuring all the way."""
    half = {f"{y}-{m:02d}": 500.0 for y in (2020, 2021) for m in range(1, 13)}
    data = with_radar({**half, "2020-02": 50.0, "2020-03": 60.0}, {**half, "2020-02": 50.0})
    story = lake_story(timeline(data, 0.95), BEFORE, AFTER, radar_error=0.07)
    assert "Back above three quarters of full size by January 2022." in story


def test_the_limit_for_a_doubtful_photo_follows_the_lakes_own_radar_error():
    """Nakuru: a photo 20 % too low is suspicious where radar is typically 4 % off, but not
    where it is typically 8 % off."""
    for error, source in ((0.04, "radar"), (0.08, "photo")):
        data = with_radar({"2020-02": 800.0}, {})
        data["radar"]["error"] = error
        assert timeline(data, 0.95)[13]["source"] == source


def test_a_one_month_radar_dip_is_wind_not_drought():
    """Lake Mead: waves scatter the pulse back, so windy water looks like land to radar."""
    rows = timeline(with_radar({}, {"2021-06": 400.0, "2022-06": 300.0, "2022-07": 350.0}), 0.95)
    by_month = {r["month"]: r for r in rows}
    assert by_month["2021-06"] == {"month": "2021-06", "water_ha": None, "source": None}
    assert by_month["2022-06"]["water_ha"] == 300.0  # two months in a row: believed


def test_key_figures_are_the_storys_numbers():
    low_before = {m: 500.0 for m in months(BEFORE)}
    assert key_figures(series(low_before), BEFORE, AFTER) == {
        "full_ha": 1000.0, "before_ha": 500.0, "after_ha": 1000.0}
    assert key_figures(series({}, seen=0.0), BEFORE, AFTER) is None       # nothing seen clearly
    assert key_figures(series({}, default=0.0), BEFORE, AFTER) is None    # no water at all
    only_after = dict.fromkeys(months(BEFORE), 0.0)                       # before: all cloud
    assert key_figures(series({}, seen=only_after), BEFORE, AFTER)["before_ha"] is None
