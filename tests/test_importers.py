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
        "row_set": ["test", "test"], "in_balanced": [True, False],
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
    assert abs(out.iloc[0]["median"] - 1.2) < 1e-12



def test_import_neuraltfr_includes_unbalanced_direct_forecast_rows(tmp_path, monkeypatch):
    module = load_script("import_neuraltfr")
    predictions = pd.DataFrame({
        "id": [643, 156], "period": [2023, 2023], "year": [2024, 2024],
        "row_set": ["test", "test"], "in_balanced": [False, False],
        "y_hat_025": [1.0, 1.1], "y_hat_100": [1.1, 1.2], "y_hat_500": [1.2, 1.3],
        "y_hat_900": [1.3, 1.4], "y_hat_975": [1.4, 1.5],
    })
    monkeypatch.setattr(pd, "read_parquet", lambda path: predictions.copy())
    wpp_file = tmp_path / "wpp.csv"
    pd.DataFrame({"loc_id": [643, 156], "iso3": ["RUS", "CHN"]}).to_csv(wpp_file, index=False)
    result = module.import_predictions(
        tmp_path / "forecast_predictions.parquet", wpp_file, tmp_path / "out.csv",
        include_unbalanced=True,
    )
    assert len(result) == 2
    assert set(result.iso3) == {"RUS", "CHN"}
    assert set(result.origin) == {2023}
