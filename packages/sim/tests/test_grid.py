"""sg sim scenario-grid (SG-34 gap fill): combinations, common random numbers, direction."""

from __future__ import annotations

import pytest

from sg_sim.config import load_config
from sg_sim.grid import LEVERS, combos, default_bounds, scenario_grid, sensitivity
from sg_sim.run import DayInputs, complete_inputs


def _base() -> dict[str, int]:
    import datetime as dt

    cfg = load_config()
    day = complete_inputs(
        DayInputs(regular_patients=420, morning_staff_present=3, date=dt.date(2026, 11, 3)), cfg
    )
    return day.model_dump(exclude={"date"})


def test_combos_respect_the_volunteer_rule_and_the_cap() -> None:
    bounds = {k: (1, 2) for k in LEVERS}
    out = combos(bounds)
    assert all(c["ot_available_staff"] <= c["morning_staff_present"] for c in out)
    assert len(out) == 2**4 * 2 - 2**3  # volunteers=2 with morning=1 is dropped
    with pytest.raises(ValueError, match="narrow the bounds"):
        combos({k: (0, 6) for k in LEVERS})


def test_default_bounds_start_at_the_plan() -> None:
    base = _base()
    bounds = default_bounds(base, max_add=1)
    assert bounds["morning_staff_present"] == (3, 4)
    assert bounds["ot_available_staff"] == (0, 4)


def test_grid_is_deterministic_and_more_morning_staff_never_hurts() -> None:
    cfg = load_config()
    base = _base()
    bounds = {k: (int(base[k]), int(base[k])) for k in LEVERS}
    bounds["morning_staff_present"] = (3, 4)
    a = scenario_grid(base, cfg, bounds, reps=4, seed=7)
    b = scenario_grid(base, cfg, bounds, reps=4, seed=7)
    assert a.equals(b)
    assert len(a) == 2
    slope = sensitivity(a)
    assert slope["morning_staff_present"] <= 0
    assert {"ot_mean", "ot_p10", "ot_p90"} <= set(a.columns)
