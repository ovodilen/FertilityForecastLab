import importlib.util
from pathlib import Path

import pandas as pd
import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "run_abm_replicate_sensitivity.py"
spec = importlib.util.spec_from_file_location("abm_replicate_sensitivity", SCRIPT)
sensitivity = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sensitivity)


def test_replicate_prefix_quantiles_use_only_the_requested_nested_draws():
    rows = []
    for code, shift in [("RUS", 0.0), ("USA", 0.5)]:
        for replicate in range(10):
            rows.append({
                "iso3": code, "origin": 2006, "replicate": replicate,
                "year": 2007, "tfr": 1.0 + shift + replicate,
            })
    draws = pd.DataFrame(rows)

    result = sensitivity.summarize_replicate_prefix(draws, 5)

    assert len(result) == 2
    rus = result.loc[result.iso3 == "RUS"].iloc[0]
    assert rus.replicates == 5
    assert rus.q025 == pytest.approx(1.1)
    assert rus.q10 == pytest.approx(1.4)
    assert rus["median"] == pytest.approx(3.0)
    assert rus.q90 == pytest.approx(4.6)
    assert rus.q975 == pytest.approx(4.9)
    assert rus.q025 <= rus.q10 <= rus["median"] <= rus.q90 <= rus.q975


def test_replicate_prefixes_are_nested_and_keep_the_same_cell_keys():
    draws = pd.DataFrame({
        "iso3": ["RUS"] * 8,
        "origin": [2006] * 8,
        "replicate": list(range(8)),
        "year": [2007] * 8,
        "tfr": [1.0, 1.2, 1.1, 1.5, 1.3, 1.4, 1.6, 1.7],
    })

    small = sensitivity.summarize_replicate_prefix(draws, 4)
    large = sensitivity.summarize_replicate_prefix(draws, 8)

    assert small[["iso3", "origin", "year"]].equals(
        large[["iso3", "origin", "year"]]
    )
    assert small.loc[0, "replicates"] == 4
    assert large.loc[0, "replicates"] == 8
    assert small.loc[0, "median"] == pytest.approx(1.15)
    assert large.loc[0, "median"] == pytest.approx(1.35)



def test_score_predictions_uses_matched_observed_country_years():
    predictions = pd.DataFrame({
        "iso3": ["RUS", "USA"],
        "origin": [2006, 2006],
        "year": [2007, 2007],
        "q025": [1.0, 1.5],
        "q10": [1.2, 1.7],
        "median": [1.4, 1.9],
        "q90": [1.6, 2.1],
        "q975": [1.8, 2.3],
        "replicates": [50, 50],
    })
    observed = pd.DataFrame({
        "iso3": ["RUS", "USA"],
        "year": [2007, 2007],
        "tfr": [1.5, 2.0],
    })

    result = sensitivity.score_predictions(predictions, observed)

    assert result["n_cells"] == 2
    assert result["n_countries"] == 2
    assert result["MAE"] == pytest.approx(0.1)
    assert result["coverage_80_pct"] == pytest.approx(100.0)
    assert result["coverage_95_pct"] == pytest.approx(100.0)
