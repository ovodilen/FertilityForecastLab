import importlib.util
from pathlib import Path

import pandas as pd

SCRIPT = Path(__file__).parents[1] / "scripts" / "run_modern_vintage_backtest.py"
spec = importlib.util.spec_from_file_location("modern_backtest", SCRIPT)
modern = importlib.util.module_from_spec(spec)
spec.loader.exec_module(modern)


def _write_projection(path: Path, code: int, years: tuple[int, int],
                      values: tuple[float, float]) -> None:
    pd.DataFrame({
        "country_code": [code],
        "country": ["Testland"],
        str(years[0]): [values[0]],
        str(years[1]): [values[1]],
    }).to_csv(path, sep="\t", index=False)


def test_import_bayestfr_maps_wpp_country_codes(tmp_path):
    values = {
        "central": (2.0, 1.9), "q10": (1.8, 1.7), "q90": (2.2, 2.1),
        "q025": (1.6, 1.5), "q975": (2.4, 2.3),
    }
    paths = {}
    for key, value in values.items():
        path = tmp_path / f"{key}.txt"
        _write_projection(path, 840, (2022, 2023), value)
        paths[key] = path
    mapping = pd.DataFrame({"loc_id": [840], "iso3": ["USA"]})
    result = modern.import_bayes(paths, mapping, (2022, 2023), 2021, "WPP2022")
    assert len(result) == 2
    assert set(result.iso3) == {"USA"}
    assert set(result.year) == {2022, 2023}
    assert result.loc[result.year == 2022, "central"].iloc[0] == 2.0
    assert set(result.release) == {"WPP2022"}
    assert set(result.origin) == {2021}


def test_import_neuraltfr_does_not_drop_unbalanced_forecasts(tmp_path, monkeypatch):
    rows = []
    for seed, base in [(1, 1.9), (2, 2.1)]:
        rows.append({
            "id": 840, "period": 2021, "year": 2022, "row_set": "test",
            "in_balanced": False, "seed": seed,
            "y_hat_025": base - 0.4, "y_hat_100": base - 0.2,
            "y_hat_500": base, "y_hat_900": base + 0.2, "y_hat_975": base + 0.4,
        })
    monkeypatch.setattr(modern.pd, "read_parquet", lambda _: pd.DataFrame(rows))
    mapping = pd.DataFrame({"loc_id": [840], "iso3": ["USA"]})
    result = modern.import_neural(tmp_path / "forecast.parquet", mapping, 2021)
    assert len(result) == 1
    assert result.iso3.iloc[0] == "USA"
    assert result["central"].iloc[0] == 2.0


def test_score_window_uses_one_common_country_year_cohort():
    records = []
    for model, adjustment in [("ABM", 0.1), ("NeuralTFR", 0.0), ("PooledSplineQR", 0.05), ("BayesTFR", 0.2), ("IHME GBD 2021", -0.1)]:
        for iso3, actual in [("AAA", 2.0), ("BBB", 1.8)]:
            central = actual + adjustment
            records.append({
                "model": model, "iso3": iso3, "origin": 2023 if model != "IHME GBD 2021" else 2021, "year": 2024,
                "q025": central - 0.5, "q10": float("nan") if model == "IHME GBD 2021" else central - 0.2,
                "central": central, "q90": float("nan") if model == "IHME GBD 2021" else central + 0.2,
                "q975": central + 0.5,
            })
    records.append({
        "model": "ABM", "iso3": "CCC", "origin": 2023, "year": 2024,
        "q025": 1.7, "q10": 1.9, "central": 2.2, "q90": 2.4, "q975": 2.7,
    })
    predictions = pd.DataFrame(records)
    observed = pd.DataFrame({
        "iso3": ["AAA", "BBB", "CCC"], "year": [2024] * 3, "tfr": [2.0, 1.8, 2.1],
    })
    weights = pd.DataFrame({"iso3": ["AAA", "BBB"], "exposure_weight": [10.0, 20.0]})
    scores, countries, summary, coverage = modern.score_window(
        predictions, observed, weights, [2024], "year_2024"
    )
    assert set(scores.model) == set(modern.MODELS)
    assert scores.n_cells.nunique() == 1 and scores.n_cells.iloc[0] == 2
    assert scores.n_countries.nunique() == 1 and scores.n_countries.iloc[0] == 2
    assert len(countries) == 10
    assert summary["n_observed_cells"] == 3
    assert summary["n_cells"] == 2
    assert summary["n_excluded_observed_cells"] == 1
    excluded = coverage.loc[coverage.iso3 == "CCC"].iloc[0]
    assert bool(excluded.has_abm_forecast)
    assert not bool(excluded.has_neuraltfr_forecast)
    assert not bool(excluded.has_bayestfr_forecast)
    assert "has_ihme_gbd_forecast" not in coverage.columns
    assert excluded.missing_models == "NeuralTFR;PooledSplineQR;BayesTFR"
    assert "IHME GBD 2021" not in excluded.missing_models
    assert not bool(excluded.in_common_cohort)
    ihme = scores.loc[scores.model.eq("IHME GBD 2021")].iloc[0]
    assert pd.isna(ihme.coverage80_pct)
    assert pd.isna(ihme.winkler80)
    assert ihme.coverage95_pct == 100.0


def test_import_wpp2024_accepts_annual_origin_2023_forecasts(tmp_path):
    values = {
        "central": (1.7, 1.6), "q10": (1.5, 1.4), "q90": (1.9, 1.8),
        "q025": (1.3, 1.2), "q975": (2.1, 2.0),
    }
    paths = {}
    for key, value in values.items():
        path = tmp_path / f"{key}.txt"
        _write_projection(path, 840, (2024, 2025), value)
        paths[key] = path
    mapping = pd.DataFrame({"loc_id": [840], "iso3": ["USA"]})
    result = modern.import_bayes(paths, mapping, (2024, 2025), 2023, "WPP2024")
    assert len(result) == 2
    assert set(result.origin) == {2023}
    assert set(result.release) == {"WPP2024"}
    assert result.loc[result.year == 2024, "central"].iloc[0] == 1.7


def test_import_abm_normalizes_its_median_to_central_name(tmp_path):
    frame = pd.DataFrame({
        "iso3": ["USA"], "loc_id": [840], "origin": [2023], "year": [2024],
        "q025": [1.0], "q10": [1.2], "median": [1.5], "q90": [1.8], "q975": [2.0],
    })
    path = tmp_path / "abm.csv"
    frame.to_csv(path, index=False)
    result = modern.import_abm(path, 2023)
    assert result.central.iloc[0] == 1.5
    assert "median" not in result.columns


def test_import_neural_uses_published_origin_2023_forecasts(tmp_path, monkeypatch):
    row = {
        "id": 840, "period": 2023, "year": 2024, "row_set": "test",
        "in_balanced": False, "seed": 1234,
        "y_hat_025": 1.1, "y_hat_100": 1.3, "y_hat_500": 1.5,
        "y_hat_900": 1.7, "y_hat_975": 1.9,
    }
    monkeypatch.setattr(modern.pd, "read_parquet", lambda _: pd.DataFrame([row]))
    mapping = pd.DataFrame({"loc_id": [840], "iso3": ["USA"]})
    result = modern.import_neural(tmp_path / "forecast.parquet", mapping, 2023)
    assert result.iloc[0].origin == 2023
    assert result.iloc[0].year == 2024
    assert result.iloc[0].central == 1.5
