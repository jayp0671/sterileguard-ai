"""SG-30: weekly retrain issue body (metrics, gates, SHAP diff). Synthetic numbers only."""

from __future__ import annotations

from typing import Any

from sg_ml import candidate


def run(run_id: str, fs: str, mae: float, passed: bool) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "feature_set": fs,
        "metrics": {
            "regression": {"hgb_p50": {"mae": mae, "rmse": mae * 1.3, "coverage_80": 0.8}},
            "classification": {"hgb_classifier": {"macro_f1": 0.7, "recall_high": 0.8}},
        },
        "gates": [
            {
                "name": "beats_baselines",
                "required": True,
                "passed": passed,
                "value": 0.8,
                "threshold": 0.85,
                "message": "",
            },
        ],
        "shap_global": [
            {"feature": "regular_patients", "mean_abs_shap": 1.2},
            {"feature": "mf_cases", "mean_abs_shap": 0.9},
        ],
    }


def test_issue_body_compares_with_active_and_never_activates() -> None:
    active = {
        "full": {
            "version": "20261101-0000-abc1234",
            "metrics": run("old", "full", 1.5, True)["metrics"],
            "shap_global_top10": [
                {"feature": "mf_cases", "mean_abs_shap": 1.0},
                {"feature": "washers_up", "mean_abs_shap": 0.5},
            ],
        }
    }
    body = candidate.issue_body(
        [run("r1", "full", 1.2, True), run("r2", "core", 1.4, False)],
        active,
        {"r1": "20261206-1400-def5678"},
    )
    assert "Nothing was activated" in body
    assert "Model estimate, not a guarantee." in body
    assert "| candidate `r1` | full | 1.200 |" in body
    assert "| active `20261101-0000-abc1234` | full | 1.500 |" in body
    assert "registered as candidate `20261206-1400-def5678`" in body
    assert "`r2` (core): not registered" in body
    assert "| beats_baselines | yes | FAIL |" in body
    assert "| 1 | regular_patients | 1.200 | new |" in body
    assert "| 2 | mf_cases | 0.900 | 1 |" in body
    assert "Left the top 10: washers_up." in body


def test_missing_values_render_as_na() -> None:
    assert candidate._num(None) == "n/a"
    assert candidate.summary({})["mae"] is None
    assert candidate.gates_table({}) == "_Gates not evaluated._"
