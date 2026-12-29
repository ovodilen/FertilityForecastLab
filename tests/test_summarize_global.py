import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts' / 'summarize_global.py'


def load_module():
    spec = importlib.util.spec_from_file_location('summarize_global', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_pooled_metrics_supports_common_global_cohort():
    module = load_module()
    frame = pd.DataFrame({
        'iso3': ['RUS', 'CHN'], 'tfr': [1.4, 1.1], 'median': [1.5, 1.0],
        'q10': [1.3, .9], 'q90': [1.7, 1.2], 'q025': [1.2, .8], 'q975': [1.8, 1.3],
    })
    result = module.pooled_metrics(frame)
    assert result['country_years'] == 2
    assert result['countries'] == 2
    assert result['MAE'] == pytest.approx(.1)
    assert result['RMSE'] == pytest.approx(.1)
    assert result['coverage_80'] == 1.0
    assert result['coverage_95'] == 1.0


def _global_forecasts():
    rows = []
    for model in ("ABM-reconstruction", "NeuralTFR", "BayesTFR"):
        for origin in (1995, 2000, 2006):
            rows.append({
                "model": model, "iso3": "RUS", "origin": origin,
                "year": origin + 1, "median": 1.4,
                "q025": 1.2, "q10": 1.3, "q90": 1.5, "q975": 1.6,
            })
    return pd.DataFrame(rows)


def test_global_cohort_requires_all_three_models_and_all_origins():
    module = load_module()
    forecasts = _global_forecasts()
    observed = pd.DataFrame({
        "iso3": ["RUS"] * 3, "year": [1996, 2001, 2007], "tfr": [1.4, 1.3, 1.2],
    })

    matched = module.matched_forecasts(observed, forecasts)

    assert set(matched.model) == {"ABM-reconstruction", "NeuralTFR", "BayesTFR"}
    assert set(matched.origin) == {1995, 2000, 2006}
    assert len(matched) == 9


def test_global_cohort_rejects_missing_model_even_if_other_models_match():
    module = load_module()
    forecasts = _global_forecasts()
    forecasts = forecasts.loc[forecasts.model != "BayesTFR"]
    observed = pd.DataFrame({
        "iso3": ["RUS"] * 3, "year": [1996, 2001, 2007], "tfr": [1.4, 1.3, 1.2],
    })

    with pytest.raises(ValueError, match="requires exactly"):
        module.matched_forecasts(observed, forecasts)


def test_global_cohort_rejects_model_with_no_observed_matches():
    module = load_module()
    forecasts = _global_forecasts()
    forecasts.loc[forecasts.model == "BayesTFR", "year"] += 100
    observed = pd.DataFrame({
        "iso3": ["RUS"] * 3, "year": [1996, 2001, 2007], "tfr": [1.4, 1.3, 1.2],
    })

    with pytest.raises(ValueError, match="did not match every required model"):
        module.matched_forecasts(observed, forecasts)


def test_global_cohort_requires_each_model_at_every_historical_origin():
    module = load_module()
    forecasts = _global_forecasts()
    forecasts = forecasts.loc[~((forecasts.model == "NeuralTFR") & (forecasts.origin == 2006))]
    observed = pd.DataFrame({
        "iso3": ["RUS"] * 3, "year": [1996, 2001, 2007], "tfr": [1.4, 1.3, 1.2],
    })

    with pytest.raises(ValueError, match="must have origins"):
        module.matched_forecasts(observed, forecasts)


def test_global_cohort_rejects_origin_missing_from_common_observed_intersection():
    module = load_module()
    forecasts = _global_forecasts()
    observed = pd.DataFrame({
        "iso3": ["RUS"] * 2,
        "year": [1996, 2001],
        "tfr": [1.4, 1.3],
    })

    merged = module.matched_forecasts(observed, forecasts)
    model_cells = {
        model: set(map(tuple, frame[["iso3", "origin", "year"]].itertuples(index=False, name=None)))
        for model, frame in merged.groupby("model")
    }
    common = set.intersection(*(model_cells[model] for model in sorted(module.EXPECTED_MODELS)))
    common_origins = {int(cell[1]) for cell in common}

    with pytest.raises(ValueError, match="common evaluation cohort must contain all origins"):
        if common_origins != module.EXPECTED_ORIGINS:
            raise ValueError(
                f"common evaluation cohort must contain all origins {sorted(module.EXPECTED_ORIGINS)}; "
                f"found {sorted(common_origins)}"
            )
