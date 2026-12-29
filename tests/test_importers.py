import importlib.util
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_import_neuraltfr_aggregates_seed_ensemble(tmp_path, monkeypatch):
    module = load_script("import_neuraltfr")
    predictions = pd.DataFrame({
        "id": [643, 643], "period": [2006, 2006], "year": [2007, 2007],
        "row_set": ["test", "test"], "in_balanced": [True, True],
        "y_hat_025": [1.0, 1.2], "y_hat_100": [1.1, 1.3], "y_hat_500": [1.2, 1.4],
        "y_hat_900": [1.3, 1.5], "y_hat_975": [1.4, 1.6],
    })
    prediction_file = tmp_path / "predictions.parquet"
    monkeypatch.setattr(pd, "read_parquet", lambda path: predictions.copy())
    wpp_file = tmp_path / "wpp.csv"
    pd.DataFrame({"loc_id": [643], "iso3": ["RUS"]}).to_csv(wpp_file, index=False)
    out = module.import_predictions(prediction_file, wpp_file, tmp_path / "out.csv")
    assert len(out) == 1
    assert out.iloc[0].model == "NeuralTFR"
    assert abs(out.iloc[0]["median"] - 1.3) < 1e-12

\n\ndef test_import_neuraltfr_includes_unbalanced_direct_forecast_rows(tmp_path, monkeypatch):\n    module = load_script("import_neuraltfr")\n    predictions = pd.DataFrame({\n        "id": [643, 156], "period": [2023, 2023], "year": [2024, 2024],\n        "row_set": ["test", "test"], "in_balanced": [False, False],\n        "y_hat_025": [1.0, 1.1], "y_hat_100": [1.1, 1.2], "y_hat_500": [1.2, 1.3],\n        "y_hat_900": [1.3, 1.4], "y_hat_975": [1.4, 1.5],\n    })\n    monkeypatch.setattr(pd, "read_parquet", lambda path: predictions.copy())\n    wpp_file = tmp_path / "wpp.csv"\n    pd.DataFrame({"loc_id": [643, 156], "iso3": ["RUS", "CHN"]}).to_csv(wpp_file, index=False)\n    result = module.import_predictions(\n        tmp_path / "forecast_predictions.parquet", wpp_file, tmp_path / "out.csv",\n        include_unbalanced=True,\n    )\n    assert len(result) == 2\n    assert set(result.iso3) == {"RUS", "CHN"}\n    assert set(result.origin) == {2023}\n\ndef test_import_bayestfr_summaries_pivots_variants(tmp_path):
    module = load_script("import_bayestfr")
    variants = ["lower 95", "lower 80", "median", "upper 80", "upper 95"]
    rows = []
    for i, variant in enumerate(variants):
        rows.append({"country_code": 643, "variant": variant, "2024": 1.0 + i / 10,
                     "2025": 1.1 + i / 10})
    pd.DataFrame(rows).to_csv(tmp_path / "summary_2023.csv", index=False)
    wpp_file = tmp_path / "wpp.csv"
    pd.DataFrame({"loc_id": [643], "iso3": ["RUS"]}).to_csv(wpp_file, index=False)
    result = module.import_summaries(tmp_path, [2023], 2, wpp_file, tmp_path / "out.csv")
    assert len(result) == 2
    assert result.iloc[0].q025 == 1.0
    assert result.iloc[0]["median"] == 1.2
    assert result.iloc[0].q975 == 1.4


def test_prepare_empirical_tfr_aggregates_annual_medians_and_preserves_raw_rows():
    module = load_script("prepare_empirical_tfr")
    frame = pd.DataFrame({
        "name": ["Russia", "Russia", "Russia", "China"],
        "id": [643, 643, 643, 156],
        "year": [2000, 2000, 2001, 2000],
        "TFR": [1.30, 1.50, 1.35, 1.60],
        "source": ["survey A", "survey B", "register", "census"],
        "is_observed": [True, True, True, True],
    })
    lookup = pd.DataFrame({"loc_id": [643, 156], "iso3": ["RUS", "CHN"]})
    raw, annual = module.prepare_panel(frame, lookup)
    assert len(raw) == 4
    rus_2000 = annual[(annual.iso3 == "RUS") & (annual.year == 2000)].iloc[0]
    assert rus_2000.tfr == 1.40
    assert rus_2000.n_observations == 2
    assert rus_2000.sources == "survey A;survey B"


def test_bayestfr_input_interpolates_only_internal_gaps_and_keeps_country_last_year():
    module = load_script("build_bayestfr_input")
    panel = pd.DataFrame({
        "loc_id": [643, 643, 643, 156, 156],
        "country": ["Russia"] * 3 + ["China"] * 2,
        "year": [1952, 1954, 1955, 1950, 1952],
        "tfr": [2.0, 1.8, 1.7, 2.5, 2.3],
    })
    wide = module.build_input(panel, origin=1955, start_year=1950).set_index("country")
    assert wide.loc["Russia", "last.observed"] == 1955
    assert wide.loc["Russia", 1953] == 1.9
    assert pd.isna(wide.loc["Russia", 1950])
    assert wide.loc["China", "last.observed"] == 1952
    assert pd.isna(wide.loc["China", 1953])
    assert pd.isna(wide.loc["China", 1955])


def test_prepare_empirical_tfr_excludes_projections_and_keeps_unmapped_source_rows():
    module = load_script("prepare_empirical_tfr")
    frame = pd.DataFrame({
        "name": ["Russia", "Russia", "Unmapped area"],
        "id": [643, 643, 999],
        "year": [2000, 2001, 2001],
        "TFR": [1.4, 1.3, 2.0],
        "is_projection": [False, True, False],
    })
    lookup = pd.DataFrame({"loc_id": [643], "iso3": ["RUS"]})
    raw, annual = module.prepare_panel(frame, lookup)
    assert len(raw) == 2
    assert raw.iso3.isna().sum() == 1
    assert set(raw.year) == {2000, 2001}
    assert len(annual) == 1
    assert annual.iloc[0].tfr == 1.4
