import importlib.util
from pathlib import Path

import pandas as pd

SCRIPT = Path(__file__).with_name("run_modern_vintage_backtest.py")
spec = importlib.util.spec_from_file_location("modern_backtest", SCRIPT)
modern = importlib.util.module_from_spec(spec)
spec.loader.exec_module(modern)


def _write_projection(path: Path, code: int, years: tuple[int, int],
                      values: tuple[float, float]) -> None:
    pd.DataFrame({"country_code": [code], "country": ["Testland"],
                  str(years[0]): [values[0]], str(years[1]): [values[1]]}).to_csv(
                      path, sep="\t", index=False)


def test_import_bayestfr_maps_wpp_country_codes(tmp_path):
    vals = {"central": (2.0, 1.9), "q10": (1.8, 1.7), "q90": (2.2, 2.1),
            "q025": (1.6, 1.5), "q975": (2.4, 2.3)}
    paths = {}
    for key, value in vals.items():
        path = tmp_path / f"{key}.txt"
        _write_projection(path, 840, (2022, 2023), value)
        paths[key] = path
    mapping = pd.DataFrame({"loc_id": [840], "iso3": ["USA"]})
    result = modern.import_bayes(paths, mapping, years=(2022, 2023), origin=2021,
                                release="WPP0022")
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
    path = tmp_path / "forecast.parquet"
    monkeypatch.setattr(modern.pd, "read_parquet", lambda _: pd.DataFrame(rows))
    mapping = pd.DataFrame({"loc_id": [840], "iso3": ["USA"]})
    result = modern.import_neural(path, mapping)
    assert len(result) == 1
    assert result.iso3.iloc[0] == "USA"
    assert result["central"].iloc[0] == 2.0


def test_score_window_uses_one_common_country_year_cohort():
    records = []
    for model, adjustment in [("ABM", 0.1), ("NeuralTFR", 0.0), ("BayesTFR", 0.2)]:
        for iso3, actual in [("AAA", 2.0), ("BBB", 1.8)]:
            median = actual + adjustment
            records.append({
                "model": model, "iso3": iso3, "origin": 2021, "year": 2022,
                "q025": median - 0.5, "q10": median - 0.2, "central": median,
                "q90": median + 0.2, "q975": median + 0.5,
            })
    predictions = pd.DataFrame(records)
    observed = pd.DataFrame({"iso3": ["AAA", "BBB", "CCC"], "year": [2022] * 3,
                             "tfr": [2.0, 1.8, 2.1]})
    weights = pd.DataFrame({"iso3": ["AAA", "BBB"], "exposure_weight": [10.0, 20.0]})
    scores, countries, summary = modern.score_window(
        predictions, observed, weights, [2022], "year_2022"
    )
    assert set(scores.model) == {"ABM", "NeuralTFR", "BayesTFR"}
    assert scores.n_cells.nunique() == 1 and scores.n_cells.iloc[0] == 2
    assert scores.n_countries.nunique() == 1 and scores.n_countries.iloc[0] == 2
    assert len(countries) == 6
    assert summary["n_cells"] == 2


def test_import_wpp2024_accepts_annual_origin_2023_forecasts(tmp_path):
    values = {"central": (1.7, 1.6), "q10": (1.5, 1.4), "q90": (1.9, 1.8),
              "q025": (1.3, 1.2), "q975": (2.1, 2.0)}
    paths = {}
    for key, value in values.items():
        path = tmp_path / f"{key}.txt"
        _write_projection(path, 840, (2024, 2025), value)
        paths[key] = path
    mapping = pd.DataFrame({"loc_id": [840], "iso3": ["USA"]})
    result = modern.import_bayes(paths, mapping, years=(2024, 2025), origin=2023,
                                 release="WPP0024")
    assert len(result) == 2
    assert set(result.origin) == {2023}
    assert set(result.release) == {"WPP0024"}
    assert result.loc[result.year == 2024, "central"].iloc[0] == 1.7


def test_import_abm_normalizes_its_median_to_central_name(tmp_path):
    frame = pd.DataFrame({
        "iso3": ["USA"], "loc_id": [840], "origin": [2023], "year": [2024],
        "q025": [1.0], "q10": [1.2], "median": [1.5], "q90": [1.8], "q975": [2.0],
    })
    path = tmp_path / "abm.csv"
    frame.to_csv(path, index=False)
    result = modern.import_abm(path, origin=2023)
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
    result = modern.import_neural(tmp_path / "forecast.parquet", mapping, origin=2023)
    assert result.iloc[0].origin == 2023
    assert result.iloc[0].year == 2024
    assert result.iloc[0].central == 1.5
