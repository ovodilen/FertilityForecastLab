from __future__ import annotations

import pandas as pd
import pytest

from scripts.evaluate_ffn_uncertainty import evaluate


def _write_forecasts(directory, label, full=True):
    rows = []
    for split, countries in (
        ("temporal_test", ["AAA", "BBB", "CCC"]),
        ("country_holdout_test", ["DDD", "EEE", "FFF"]),
    ):
        for index, country in enumerate(countries):
            for horizon in (1, 2):
                actual = 2.0 + index * 0.1
                persistence = 2.5
                if full:
                    median = actual + (0.1 if split == "temporal_test" else 0.4)
                else:
                    median = actual + (0.3 if split == "temporal_test" else 0.2)
                rows.append({
                    "split": split,
                    "model": label,
                    "iso3": country,
                    "loc_id": index + 1,
                    "origin": 2000 if split == "temporal_test" else 2005,
                    "year": (2000 if split == "temporal_test" else 2005) + horizon,
                    "horizon": horizon,
                    "actual_tfr": actual,
                    "last_observed_tfr": persistence,
                    "q025": median - 0.2,
                    "q10": median - 0.1,
                    "median": median,
                    "q90": median + 0.1,
                    "q975": median + 0.2,
                })
    path = directory / f"{label}.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def test_country_cluster_bootstrap_reports_paired_comparisons_and_routing(tmp_path):
    full = _write_forecasts(tmp_path, "full", full=True)
    static = _write_forecasts(tmp_path, "static", full=False)

    result = evaluate(full, static, replicates=1000, seed=7)

    temporal = result["splits"]["temporal_test"]
    heldout = result["splits"]["country_holdout_test"]
    assert temporal["n_countries"] == 3
    assert heldout["n_countries"] == 3
    assert temporal["full_minus_persistence"]["row_weighted"]["estimate"] < 0
    assert temporal["full_minus_static_only"]["row_weighted"]["estimate"] < 0
    assert heldout["full_minus_static_only"]["row_weighted"]["estimate"] > 0
    assert result["country_coverage_routing_diagnostic"]["n_countries"] == 6
    assert (
        result["country_coverage_routing_diagnostic"]["routed_minus_full_everywhere"]
        ["row_weighted"]["estimate"] < 0
    )
    assert (
        result["country_coverage_routing_diagnostic"]["routed_minus_static_everywhere"]
        ["row_weighted"]["estimate"] < 0
    )


def test_country_cluster_bootstrap_rejects_nonmatching_forecast_keys(tmp_path):
    full = _write_forecasts(tmp_path, "full", full=True)
    static = _write_forecasts(tmp_path, "static", full=False)
    frame = pd.read_csv(static)
    frame.loc[0, "horizon"] = 9
    frame.to_csv(static, index=False)

    with pytest.raises(ValueError, match="do not match exactly"):
        evaluate(full, static, replicates=1000)
