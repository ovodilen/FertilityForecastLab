import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "run_abm_nested_uncertainty.py"
spec = importlib.util.spec_from_file_location("abm_nested_uncertainty", SCRIPT)
nested = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nested)


def test_nested_variance_decomposition_corrects_between_state_means_for_process_noise():
    rows = []
    values_by_state = {
        0: [0.10, 0.20, 0.10, 0.20],
        1: [0.40, 0.50, 0.40, 0.50],
    }
    for state, values in values_by_state.items():
        for process, value in enumerate(values):
            rows.append({
                "iso3": "RUS",
                "origin": 2000,
                "year": 2001,
                "state_replicate": state,
                "process_replicate": process,
                "tfr": value,
                "births": 100.0,
                "female_exposure_15_49": 10_000.0,
            })

    predictions, components = nested.summarize_nested_draws(pd.DataFrame(rows))
    row = components.iloc[0]

    assert row.within_process_variance == pytest.approx(
        np.mean([np.var(values_by_state[0], ddof=1), np.var(values_by_state[1], ddof=1)])
    )
    raw_between = np.var([np.mean(values_by_state[0]), np.mean(values_by_state[1])], ddof=1)
    assert row.between_state_variance_raw == pytest.approx(raw_between)
    assert row.between_state_variance_mc_corrected == pytest.approx(
        raw_between - row.within_process_variance / 4
    )
    assert row.total_variance_component_sum == pytest.approx(
        row.within_process_variance + max(0.0, row.between_state_variance_mc_corrected)
    )
    assert predictions.loc[0, "state_replicates"] == 2
    assert predictions.loc[0, "process_replicates_per_state"] == 4
    assert predictions.loc[0, "q025"] <= predictions.loc[0, "q10"]
    assert predictions.loc[0, "q10"] <= predictions.loc[0, "median"]
    assert predictions.loc[0, "median"] <= predictions.loc[0, "q90"]
    assert predictions.loc[0, "q90"] <= predictions.loc[0, "q975"]


def test_nested_variance_decomposition_preserves_negative_corrected_component():
    rows = []
    for state, values in {
        0: [0.0, 10.0],
        1: [0.0, 10.0],
    }.items():
        for process, value in enumerate(values):
            rows.append({
                "iso3": "RUS",
                "origin": 2000,
                "year": 2001,
                "state_replicate": state,
                "process_replicate": process,
                "tfr": value,
                "births": 100.0,
                "female_exposure_15_49": 10_000.0,
            })

    _, components = nested.summarize_nested_draws(pd.DataFrame(rows))
    row = components.iloc[0]

    assert row.between_state_variance_raw == pytest.approx(0.0)
    assert row.between_state_variance_mc_corrected < 0
    assert row.negative_corrected_between_component
    assert row.between_state_variance_nonnegative == pytest.approx(0.0)


def test_run_nested_draws_holds_each_initial_state_fixed_within_process_replicates(monkeypatch):
    make_calls = []
    simulate_initial_ids = []
    state_counter = {"value": 0}

    def fake_make_initial_agents(
        population, fertility, origin, config, rng, initial_parity_distribution=None
    ):
        state_counter["value"] += 1
        frame = pd.DataFrame({"state_id": [state_counter["value"]]})
        make_calls.append(frame)
        return frame

    def fake_simulate_replicate(
        fertility, population, mortality, origin, horizon, config, seed,
        mortality_projection=None, initial_agents=None,
    ):
        simulate_initial_ids.append(id(initial_agents))
        state_id = int(initial_agents.state_id.iloc[0])
        return pd.DataFrame({
            "year": [origin + 1, origin + 2],
            "tfr": [1.0 + state_id / 10, 1.1 + state_id / 10],
            "births": [100.0, 101.0],
            "female_exposure_15_49": [10_000.0, 9_900.0],
        })

    monkeypatch.setattr(nested, "make_initial_agents", fake_make_initial_agents)
    monkeypatch.setattr(nested, "simulate_replicate", fake_simulate_replicate)

    panel_rows = []
    for year in [2000, 2001, 2002]:
        for age in range(15, 50):
            panel_rows.append({
                "iso3": "RUS",
                "year": year,
                "age": age,
                "asfr_per_woman_year": 0.05,
                "female_population_thousands": 100.0,
                "female_qx": 0.01,
            })
    panel = pd.DataFrame(panel_rows)
    observed = pd.DataFrame({
        "iso3": ["RUS", "RUS"],
        "year": [2001, 2002],
        "tfr": [1.5, 1.4],
    })

    draws, sources = nested.run_nested_draws(
        panel,
        observed,
        ["RUS"],
        [2000],
        horizon=2,
        state_replicates=2,
        process_replicates=3,
        config=nested.ABMConfig(agents_per_age=8, seed=7),
    )

    assert len(make_calls) == 2
    assert len(simulate_initial_ids) == 6
    assert len(set(simulate_initial_ids[:3])) == 1
    assert len(set(simulate_initial_ids[3:])) == 1
    assert simulate_initial_ids[0] != simulate_initial_ids[3]
    assert set(draws.state_replicate) == {0, 1}
    assert set(draws.process_replicate) == {0, 1, 2}
    assert sources == {"RUS:2000": "wpp_asfr_fallback"}


def test_evaluate_predictions_scores_pooled_nested_quantiles():
    predictions = pd.DataFrame({
        "iso3": ["RUS", "RUS"],
        "origin": [2000, 2000],
        "year": [2001, 2002],
        "median": [1.5, 1.4],
        "q025": [1.0, 0.9],
        "q10": [1.2, 1.1],
        "q90": [1.8, 1.7],
        "q975": [2.0, 1.9],
        "mean_process_width_80": [0.1, 0.1],
        "mean_process_width_95": [0.2, 0.2],
        "total_width_80": [0.6, 0.6],
        "total_width_95": [1.0, 1.0],
    })
    observed = pd.DataFrame({
        "iso3": ["RUS", "RUS"],
        "year": [2001, 2002],
        "tfr": [1.4, 1.5],
    })

    overall, by_origin, by_country = nested.evaluate_predictions(predictions, observed)

    assert overall.loc[0, "MAE"] == pytest.approx(0.1)
    assert overall.loc[0, "mean_process_width_80"] == pytest.approx(0.1)
    assert overall.loc[0, "mean_total_width_80"] == pytest.approx(0.6)
    assert by_origin.loc[0, "n_cells"] == 2
    assert by_country.loc[0, "iso3"] == "RUS"
