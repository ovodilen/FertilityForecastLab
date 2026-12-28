import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "summarize_pilot.py"


def load_module():
    spec = importlib.util.spec_from_file_location("summarize_pilot", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_pooled_score_group_calculates_point_and_interval_metrics():
    module = load_module()
    frame = pd.DataFrame({
        "iso3": ["RUS", "CHN"],
        "tfr": [1.4, 1.1],
        "median": [1.5, 1.0],
        "q025": [1.0, 0.7],
        "q10": [1.2, 0.9],
        "q90": [1.8, 1.2],
        "q975": [1.9, 1.3],
    })
    score = module.score_group(frame)
    assert score["n_country_years"] == 2
    assert score["n_countries"] == 2
    assert score["MAE"] == pytest.approx(0.1)
    assert score["RMSE"] == pytest.approx(0.1)
    assert score["coverage_80"] == 1.0
    assert score["coverage_95"] == 1.0
