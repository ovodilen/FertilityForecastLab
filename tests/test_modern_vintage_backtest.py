import importlib.util
from pathlib import Path

import pandas as pd

SCRIPT = Path(__file__).parents[1] / "scripts" / "run_modern_vintage_backtest.py"
spec = importlib.util.spec_from_file_location("modern_backtest", SCRIPT)
modern = importlib.util.module_from_spec(spec)
spec.loader.exec_module(modern)


def write_projection(path: Path, code: int, values: tuple[float, float]) -> None:
    pd.DataFrame({"country_code": [code], "country": ["Testland"],
                  "2022": [values[0]], "2023": [values[1]]}).to_csv(path, sep="\t", index=False)


def test_import_bayes_maps_wpp_country_codes(tmp_path):
    values = {"median": (2.0, 1.9), "q10": (1.8, 1.7), "q90": (2.2, 2.1),
              "q025": (1.6, 1.5), "q975": (2.4, 2.3)}
    paths = {}
    for key, value in values.items():
        path = tmp_path / f"{key}.txt"
        write_projection(path, 840, value)
        paths[key] = path
    mapping = pd.DataFrame({"loc_id": [840], "iso3": ["USA"]})
    result = modern.import_bayes(paths, mapping, years=(2022, 2023))
    assert len(result) == 2
    assert set(result.iso3) == {"USA"}
    assert set(result.year) == {2022, 2023}
    assert result.loc[result.year == 2022, "median"].iloc[0] == 2.0


def test_import_neural_keeps_unbalanced_but_observed_forecasts(monkeypatch):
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
    result = modern.import_neural(Path("unused.parquet"), mapping)
    assert len(result) == 1
    assert result.iso3.iloc[0] == "USA"
    assert result["median"].iloc[0] == 2.0


def test_score_window_uses_one_common_country_year_cohort():
    records = []
    for model, adjustment in [("ABM", 0.1), ("NeuralTFR", 0.0), ("BayesTFR", 0.2)]:
        for iso3, actual in [("AAA", 2.0), ("BBB", 1.8)]:
            median = actual + adjustment
            records.append({
                "model": model, "iso3": iso3, "year": 2022,
                "q025": median - 0.5, "q10": median - 0.2, "median": median,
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
