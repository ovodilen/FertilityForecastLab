import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "compare_abm_forecast_versions.py"


def load_module():
    spec = importlib.util.spec_from_file_location("compare_abm_forecast_versions", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _forecasts(rows):
    return pd.DataFrame([
        {
            "model": "ABM-reconstruction",
            "iso3": iso3,
            "origin": 2000,
            "year": year,
            "median": median,
            "q025": median - 0.3,
            "q10": median - 0.15,
            "q90": median + 0.15,
            "q975": median + 0.3,
        }
        for iso3, year, median in rows
    ])


def test_compare_versions_uses_exact_common_cells_and_country_cluster_bootstrap():
    module = load_module()
    observed = pd.DataFrame({
        "iso3": ["AAA", "AAA", "BBB", "BBB", "CCC", "CCC"],
        "year": [2001, 2002, 2001, 2002, 2001, 2002],
        "tfr": [1.5, 1.4, 2.0, 1.9, 1.2, 1.1],
    })
    old = _forecasts([
        ("AAA", 2001, 1.6), ("AAA", 2002, 1.5),
        ("BBB", 2001, 1.9), ("BBB", 2002, 1.8),
        ("CCC", 2001, 1.3), ("CCC", 2002, 1.2),
    ])
    new = _forecasts([
        ("AAA", 2001, 1.55), ("AAA", 2002, 1.45),
        ("BBB", 2001, 1.95), ("BBB", 2002, 1.85),
        ("CCC", 2001, 1.25), ("CCC", 2002, 1.15),
        ("DDD", 2001, 1.4),
    ])

    overall, by_origin, by_country, analysis = module.compare_versions(
        old, new, observed, bootstrap_replicates=500, seed=7
    )

    assert overall.n_country_origin_years.tolist() == [6, 6]
    assert set(overall.version) == {"old", "new"}
    assert overall.loc[overall.version.eq("new"), "MAE"].iloc[0] == pytest.approx(0.05)
    assert set(by_origin.origin) == {2000}
    assert set(by_country.iso3) == {"AAA", "BBB", "CCC"}
    assert analysis["bootstrap"]["n_countries"] == 3
    assert analysis["diagnostics"]["common_country_origin_years"] == 6
    assert analysis["diagnostics"]["common_countries"] == ["AAA", "BBB", "CCC"]


def test_compare_versions_fails_when_no_common_cells():
    module = load_module()
    observed = pd.DataFrame({
        "iso3": ["AAA", "BBB"], "year": [2001, 2001], "tfr": [1.5, 1.3]
    })
    old = _forecasts([("AAA", 2001, 1.4)])
    new = _forecasts([("BBB", 2001, 1.4)])
    with pytest.raises(ValueError, match="no common observed forecast cells"):
        module.compare_versions(old, new, observed, bootstrap_replicates=100)
