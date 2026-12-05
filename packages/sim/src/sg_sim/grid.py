"""Simulated staffing scenario grid (`sg sim scenario-grid`, plan §16).

For one planned day, every combination of the staffing levers within bounds is simulated
`reps` times, and the overtime distribution is summarized per combination. It is the simulated
counterpart of the ML scenario engine (sg_ml.scenarios uses the same levers): a check that the
model's staffing sensitivity matches what the calibrated simulator does. Synthetic only.
"""

from __future__ import annotations

import datetime as dt
import itertools
from collections.abc import Mapping
from types import SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd

from sg_data.schema import FIELDS
from sg_sim.config import SimConfig
from sg_sim.run import DayInputs, simulate_day

# Field names come from sg_data.schema (the one place they are listed).
F = SimpleNamespace(**{f.name: f.name for f in FIELDS})
STAFF_LEVERS: tuple[str, ...] = (
    F.morning_staff_present,
    F.aft_11_staff,
    F.aft_13_staff,
    F.outside_support_staff,
)
VOLUNTEER_LEVER: str = F.ot_available_staff
LEVERS: tuple[str, ...] = (*STAFF_LEVERS, VOLUNTEER_LEVER)
MAX_COMBOS = 400


def combos(bounds: Mapping[str, tuple[int, int]]) -> list[dict[str, int]]:
    """Every lever combination in bounds; volunteers never exceed the morning staff."""
    ranges = [range(bounds[k][0], bounds[k][1] + 1) for k in LEVERS]
    out = [dict(zip(LEVERS, values, strict=True)) for values in itertools.product(*ranges)]
    out = [c for c in out if c[VOLUNTEER_LEVER] <= c[F.morning_staff_present]]
    if len(out) > MAX_COMBOS:
        raise ValueError(f"{len(out)} combinations; narrow the bounds (at most {MAX_COMBOS})")
    return out


def default_bounds(base: Mapping[str, int], max_add: int = 1) -> dict[str, tuple[int, int]]:
    """Base value up to base + max_add for each staff lever; volunteers 0..morning max."""
    bounds = {k: (int(base[k]), int(base[k]) + max_add) for k in STAFF_LEVERS}
    bounds[VOLUNTEER_LEVER] = (0, bounds[F.morning_staff_present][1])
    return bounds


def scenario_grid(
    base: Mapping[str, Any],
    cfg: SimConfig,
    bounds: Mapping[str, tuple[int, int]],
    reps: int = 30,
    seed: int = 42,
    date: dt.date | None = None,
) -> pd.DataFrame:
    """One row per combination: mean, p10, p50, p90 of overtime hours over `reps` runs.

    Every combination uses the same seeds (common random numbers), so differences between rows
    come from staffing, not from noise.
    """
    day = date or dt.date(2026, 11, 3)
    rows: list[dict[str, Any]] = []
    for combo in combos(bounds):
        values = {**base, **combo, F.date: day}
        inputs = DayInputs(**values)
        ot = np.array(
            [
                simulate_day(inputs, cfg, np.random.default_rng(seed + r)).ot_labor_hours
                for r in range(reps)
            ],
            dtype=float,
        )
        p10, p50, p90 = np.percentile(ot, [10, 50, 90])
        rows.append(
            {
                **combo,
                "ot_mean": round(float(ot.mean()), 3),
                "ot_p10": round(float(p10), 3),
                "ot_p50": round(float(p50), 3),
                "ot_p90": round(float(p90), 3),
                "ot_zero_share": round(float((ot == 0).mean()), 3),
                "reps": reps,
            }
        )
    frame = pd.DataFrame(rows)
    return frame.sort_values(["ot_mean", *LEVERS], kind="stable").reset_index(drop=True)


def sensitivity(frame: pd.DataFrame) -> dict[str, float]:
    """Mean change in simulated overtime per extra person on each staff lever (least squares
    slope across the grid). Negative means more staff, less overtime."""
    out: dict[str, float] = {}
    for lever in (*STAFF_LEVERS, VOLUNTEER_LEVER):
        x = frame[lever].astype(float).to_numpy()
        if np.var(x) == 0:
            continue
        slope = float(np.cov(x, frame["ot_mean"].to_numpy(), bias=True)[0, 1] / np.var(x))
        out[lever] = round(slope, 3)
    return out
