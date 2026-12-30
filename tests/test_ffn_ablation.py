from __future__ import annotations

import pandas as pd
import pytest

from scripts.compare_ffn_ablation import compare


def test_ablation_comparison_reports_full_static_and_persistence_deltas(tmp_path):
    full = pd.DataFrame([
        {
            "split": "temporal_test", "horizon": 1, "n": 100, "n_countries": 80,
            "MAE": 0.20, "RMSE": 0.30,
            "model_MAE_on_baseline_subset": 0.19,
            "model_RMSE_on_baseline_subset": 0.29,
            "baseline_last_tfr_MAE": 0.28, "baseline_last_tfr_RMSE": 0.38,
            "baseline_last_tfr_n": 95,
            "pinball_50": 0.10, "coverage_80": 0.78, "coverage_95": 0.94,
        }
    ])
    static = pd.DataFrame([
        {
            "split": "temporal_test", "horizon": 1, "n": 100, "n_countries": 80,
            "MAE": 0.23, "RMSE": 0.33,
            "model_MAE_on_baseline_subset": 0.22,
            "model_RMSE_on_baseline_subset": 0.32,
            "baseline_last_tfr_MAE": 0.28, "baseline_last_tfr_RMSE": 0.38,
            "baseline_last_tfr_n": 95,
            "pinball_50": 0.12, "coverage_80": 0.77, "coverage_95": 0.93,
        }
    ])
    full_path = tmp_path / "full.csv"
    static_path = tmp_path / "static.csv"
    full.to_csv(full_path, index=False)
    static.to_csv(static_path, index=False)

    result = compare(full_path, static_path)
    row = result.iloc[0]
    assert row["full_minus_static_MAE"] == pytest.approx(-0.03)
    assert row["cohort_MAE_improvement_pct"] == pytest.approx(100 * 0.03 / 0.23)
    assert row["full_minus_baseline_MAE"] == pytest.approx(-0.09)
    assert row["static_minus_baseline_MAE"] == pytest.approx(-0.06)


def test_ablation_comparison_rejects_nonmatching_horizons(tmp_path):
    full = pd.DataFrame([{
        "split": "temporal_test", "horizon": 1,
        "n": 100, "n_countries": 80,
        "MAE": 0.2, "RMSE": 0.3,
        "model_MAE_on_baseline_subset": 0.19,
        "model_RMSE_on_baseline_subset": 0.29,
        "baseline_last_tfr_MAE": 0.28, "baseline_last_tfr_RMSE": 0.38,
        "baseline_last_tfr_n": 95, "pinball_50": 0.1,
    }])
    static = full.assign(horizon=2)
    full_path, static_path = tmp_path / "full.csv", tmp_path / "static.csv"
    full.to_csv(full_path, index=False)
    static.to_csv(static_path, index=False)
    with pytest.raises(ValueError, match="identical split/horizon"):
        compare(full_path, static_path)
