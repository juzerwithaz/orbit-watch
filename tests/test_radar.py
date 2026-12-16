import numpy as np

from pipeline.radar import NO_ECHO, echo_sums, history, is_water, learn, smooth

LAND, WATER = (-7.0, -15.0), (-17.0, -23.0)  # typical VV, VH echoes in decibels


def scene(water: np.ndarray, seed: int, noise: float = 3.0) -> np.ndarray:
    """A made-up radar month in our file format: dark water, bright land, speckle."""
    rng = np.random.default_rng(seed)
    db = np.stack([np.where(water, w, l) + rng.normal(0, noise, water.shape)
                   for l, w in zip(LAND, WATER)])
    return np.round(db * 100).astype(np.int16)


def pond(rows: int, size: int = 60) -> np.ndarray:
    """Water in the top `rows` rows of a square."""
    out = np.zeros((size, size), bool)
    out[:rows] = True
    return out


def test_smooth_calms_speckle_and_keeps_missing_echo_missing():
    echo = scene(pond(0), 1)
    echo[:, 0:20, 0:20] = NO_ECHO
    out = smooth(echo)
    assert out[0, 30:].std() < (echo[0, 30:] / 100).std() / 2
    assert np.isnan(out[:, 5, 5]).all() and np.isfinite(out[:, 40, 40]).all()


def test_learning_from_added_up_months_is_the_same_as_from_all_pixels_at_once():
    water = [pond(20), pond(40)]
    x = [smooth(scene(w, i)).reshape(2, -1) for i, w in enumerate(water)]
    added = learn(sum(echo_sums(a, w.ravel()) for a, w in zip(x, water)))
    at_once = learn(echo_sums(np.hstack(x), np.hstack([w.ravel() for w in water])))
    assert np.allclose(added[0], at_once[0]) and np.isclose(added[1], at_once[1])


def test_learned_rule_tells_water_from_land():
    water = pond(30)
    x = smooth(scene(water, 1))
    rule = learn(echo_sums(x.reshape(2, -1), water.ravel()))
    found = is_water(smooth(scene(water, 2)), rule)
    assert (found == water).mean() > 0.95


def test_nothing_to_learn_when_a_class_is_missing():
    x = smooth(scene(pond(0), 1)).reshape(2, -1)
    assert learn(echo_sums(x, np.zeros(x.shape[1], bool))) is None


def months_of(levels: dict) -> tuple:
    ponds = {m: pond(rows) for m, rows in levels.items()}
    echoes = {m: scene(p, i) for i, (m, p) in enumerate(ponds.items())}
    return ponds, echoes


def test_history_measures_a_cloudy_month_and_reports_its_error():
    ponds, echoes = months_of({"2019-01": 40, "2019-06": 10, "2020-01": 35, "2020-06": 15,
                               "2020-07": 25})
    hidden = "2020-07"  # cloud: radar only
    truth = {m: (p, np.ones_like(p)) for m, p in ponds.items() if m != hidden}
    out = history(echoes.get, list(echoes), truth, np.ones((60, 60), bool))
    assert out["tested_months"] == 4 and out["error"] < 0.05
    assert out["error"] <= out["worst_error"] < 0.1
    row = next(r for r in out["monthly"] if r["month"] == hidden)
    assert abs(row["water_ha"] - ponds[hidden].sum() / 100) < 1.5


def test_history_reports_a_big_error_when_radar_cannot_tell():
    """Echoes that have nothing to do with the water (e.g. wind-roughened, or reeds)."""
    ponds, _ = months_of({f"{y}-{m:02d}": r for y in (2019, 2020) for m, r in
                          ((1, 50), (3, 5), (5, 45), (7, 10))})
    echoes = {m: scene(pond(0), i) for i, m in enumerate(ponds)}
    truth = {m: (p, np.ones_like(p)) for m, p in ponds.items()}
    out = history(echoes.get, list(echoes), truth, np.ones((60, 60), bool))
    assert out["error"] > 0.2


def test_history_needs_two_years_of_clear_months():
    """Each year is tested with a rule learned from the OTHER years, so one is not enough."""
    ponds, echoes = months_of({"2019-01": 40, "2019-06": 10})
    truth = {m: (p, np.ones_like(p)) for m, p in ponds.items()}
    assert history(echoes.get, list(echoes), truth, np.ones((60, 60), bool)) is None


def test_history_skips_a_month_the_radar_only_half_covered():
    ponds, echoes = months_of({"2019-01": 40, "2019-06": 10, "2020-01": 35, "2020-02": 30})
    echoes["2020-02"][:, :, :30] = NO_ECHO
    truth = {m: (p, np.ones_like(p)) for m, p in ponds.items() if m != "2020-02"}
    out = history(echoes.get, list(echoes), truth, np.ones((60, 60), bool))
    assert "2020-02" not in [r["month"] for r in out["monthly"]]
