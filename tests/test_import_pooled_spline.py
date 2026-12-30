from pathlib import Path
import importlib.util

import pandas as pd
import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "import_pooled_spline.py"


def load_module():
    spec = importlib.util.spec_from_file_location("import_pooled_spline", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_inputs(tmp_path: Path, *, crossed: bool = False):
    predictions_path = tmp_path / "predictions.parquet"
    wpp_path = tmp_path / "wpp.csv"
    first = [1.0, 1.1, 1.3, 1.5, 1.7]
    if crossed:
        first = [1.0, 1.4, 1.3, 1.5, 1.7]
    pd.DataFrame([
        {
            "id": 643, "period": 2023, "year": 2024,
            "row_set": "test", "in_balanced": True,
            "y_hat_025": first[0], "y_hat_100": first[1],
            "y_hat_500": first[2], "y_hat_900": first[3],
            "y_hat_975": first[4],
        },
        {
            "id": 643, "period": 2023, "year": 2025,
            "row_set": "test", "in_balanced": False,
            "y_hat_025": 0.9, "y_hat_100": 1.0,
            "y_hat_500": 1.2, "y_hat_900": 1.4,
            "y_hat_975": 1.6,
        },
        {
            "id": 643, "period": 2023, "year": 2023,
            "row_set": "train", "in_balanced": True,
            "y_hat_025": 1.0, "y_hat_100": 1.1,
            "y_hat_500": 1.3, "y_hat_900": 1.5,
            "y_hat_975": 1.7,
        },
    ]).to_parquet(predictions_path, index=False)
    pd.DataFrame({
        "loc_id": [643, 643],
        "iso3": ["RUS", "RUS"],
    }).to_csv(wpp_path, index=False)
    return predictions_path, wpp_path


def test_import_pooled_spline_keeps_balanced_test_rows_by_default(tmp_path):
    module = load_module()
    predictions, wpp = write_inputs(tmp_path)
    out = module.import_predictions(predictions, wpp, tmp_path / "out.csv")

    assert out.model.unique().tolist() == ["PooledSplineQR"]
    assert out[["iso3", "origin", "year"]].values.tolist() == [["RUS", 2023, 2024]]
    assert out.loc[0, ["q025", "q10", "median", "q90", "q975"]].tolist() == [
        1.0, 1.1, 1.3, 1.5, 1.7
    ]


def test_import_pooled_spline_can_include_unbalanced_direct_forecasts(tmp_path):
    module = load_module()
    predictions, wpp = write_inputs(tmp_path)
    out = module.import_predictions(
        predictions, wpp, tmp_path / "out.csv", include_unbalanced=True
    )

    assert out.year.tolist() == [2024, 2025]


def test_import_pooled_spline_rejects_crossing_quantiles(tmp_path):
    module = load_module()
    predictions, wpp = write_inputs(tmp_path, crossed=True)

    with pytest.raises(ValueError, match="quantiles cross"):
        module.import_predictions(predictions, wpp, tmp_path / "out.csv")


@pytest.mark.parametrize(
    ("loc_ids", "iso3_codes", "error"),
    [
        ([643, 643], ["RUS", "CHN"], "loc_id maps to more than one ISO3"),
        ([643, 644], ["RUS", "RUS"], "ISO3 code maps to more than one loc_id"),
    ],
)
def test_import_pooled_spline_rejects_ambiguous_wpp_mapping(
    tmp_path, loc_ids, iso3_codes, error
):
    module = load_module()
    predictions, wpp = write_inputs(tmp_path)
    pd.DataFrame({"loc_id": loc_ids, "iso3": iso3_codes}).to_csv(wpp, index=False)

    with pytest.raises(ValueError, match=error):
        module.import_predictions(predictions, wpp, tmp_path / "out.csv")
