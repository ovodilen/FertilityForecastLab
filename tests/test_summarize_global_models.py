import importlib.util
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "summarize_global.py"


def load_module():
    spec = importlib.util.spec_from_file_location("summarize_global", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_global_backtest_requires_and_intersects_pooled_spline_qr():
    module = load_module()
    assert module.EXPECTED_MODELS == {
        "ABM-reconstruction", "NeuralTFR", "PooledSplineQR", "BayesTFR"
    }

    forecasts = pd.DataFrame([
        {
            "model": model,
            "iso3": "RUS",
            "origin": origin,
            "year": origin + 1,
            "q025": 1.0,
            "q10": 1.1,
            "median": 1.2,
            "q90": 1.3,
            "q975": 1.4,
        }
        for model in module.EXPECTED_MODELS
        for origin in module.EXPECTED_ORIGINS
    ])
    observed = pd.DataFrame([
        {"iso3": "RUS", "year": origin + 1, "tfr": 1.25}
        for origin in module.EXPECTED_ORIGINS
    ])

    matched = module.matched_forecasts(observed, forecasts)
    common = module.common_evaluation_cells(matched)

    assert set(matched.model) == module.EXPECTED_MODELS
    assert common == {
        ("RUS", origin, origin + 1) for origin in module.EXPECTED_ORIGINS
    }
