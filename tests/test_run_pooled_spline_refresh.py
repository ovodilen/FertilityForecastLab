import importlib.util
import sys
import types
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run_pooled_spline_refresh.py"


def load_module():
    spec = importlib.util.spec_from_file_location("run_pooled_spline_refresh", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_refresh_runner_uses_requested_origin_and_pinned_spline_defaults(tmp_path, monkeypatch):
    upstream = tmp_path / "upstream"
    package = upstream / "baselines"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (upstream / "data").mkdir()
    (upstream / "data" / "empirical_tfr.csv").write_text("id,year,TFR\n1,2025,1.2\n")

    regression = types.ModuleType("baselines.regression")
    regression.FORECAST_ORIGIN = 2023
    regression.ENC_LEN = 12
    regression.HORIZON = 15
    regression.K = 3
    regression.LAMBDA = {"spline": 0.1}
    regression.THREADS = {"spline": 2}
    regression.KNOTS = {"spline": 9}
    regression.STEPS = 4000
    regression.LR = 0.05
    regression.QUANTILES = (0.025, 0.1, 0.5, 0.9, 0.975)
    seen = {}

    def tasks(stage, name, k, lam, threads, out):
        return [{
            "stage": stage, "name": name, "origin": regression.FORECAST_ORIGIN,
            "k": k, "lam": lam, "threads": threads, "out": str(out),
        }]

    def run_stage(stage, requested, jobs, out):
        seen["stage"] = stage
        seen["tasks"] = requested
        out.mkdir(parents=True, exist_ok=True)
        (out / "models").mkdir(exist_ok=True)
        (out / "models" / "forecast_2025.npz").write_bytes(b"model")
        (out / "forecast_runs.csv").write_text("period,k,lam\n2025,3,0.1\n")
        rows = []
        for year in range(2026, 2041):
            rows.append({
                "id": 1, "period": 2025, "year": year, "row_set": "test",
                "y_hat_025": 1.0, "y_hat_100": 1.1, "y_hat_500": 1.2,
                "y_hat_900": 1.3, "y_hat_975": 1.4,
            })
        pd.DataFrame(rows).to_parquet(out / "forecast_predictions.parquet", index=False)

    regression.tasks = tasks
    regression.run_stage = run_stage
    baselines = types.ModuleType("baselines")
    baselines.regression = regression
    monkeypatch.setitem(sys.modules, "baselines", baselines)
    monkeypatch.setitem(sys.modules, "baselines.regression", regression)
    module = load_module()
    monkeypatch.setattr(module.subprocess, "check_output", lambda *args, **kwargs: "pinned-sha")

    manifest = module.run_forecast(upstream, 2025, tmp_path / "output", 1)

    assert seen["stage"] == "forecast"
    assert seen["tasks"][0]["origin"] == 2025
    assert seen["tasks"][0]["k"] == 3
    assert seen["tasks"][0]["lam"] == 0.1
    assert manifest["upstream_commit"] == "pinned-sha"
    assert manifest["forecast_years"] == list(range(2026, 2041))
    assert manifest["hyperparameters"]["knots_per_predictor"] == 9


def test_refresh_runner_rejects_training_panel_after_forecast_origin(tmp_path, monkeypatch):
    upstream = tmp_path / "upstream"
    package = upstream / "baselines"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (upstream / "data").mkdir()
    (upstream / "data" / "empirical_tfr.csv").write_text(
        "id,year,TFR\n1,2025,1.2\n1,2026,1.1\n", encoding="utf-8"
    )
    regression = types.ModuleType("baselines.regression")
    baselines = types.ModuleType("baselines")
    baselines.regression = regression
    monkeypatch.setitem(sys.modules, "baselines", baselines)
    monkeypatch.setitem(sys.modules, "baselines.regression", regression)

    module = load_module()
    with pytest.raises(ValueError, match="data after origin=2025"):
        module.run_forecast(upstream, 2025, tmp_path / "output", 1)
