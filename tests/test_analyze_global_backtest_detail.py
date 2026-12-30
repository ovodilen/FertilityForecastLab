import importlib.util
from pathlib import Path

import pandas as pd
import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "analyze_global_backtest_detail.py"


def load_module():
    spec = importlib.util.spec_from_file_location("analyze_global_backtest_detail", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_inputs(tmp_path: Path):
    models = [
        "ABM-reconstruction",
        "NeuralTFR",
        "PooledSplineQR",
        "BayesTFR",
    ]
    areas = {
        "RUS": {"tfr": 1.1, "exposure_per_age": 1.0},
        "USA": {"tfr": 2.2, "exposure_per_age": 9.0},
    }
    origins = [1995, 2000, 2006]
    observed_rows = []
    forecast_rows = []
    wpp_rows = []
    for iso3, details in areas.items():
        for origin in origins:
            year = origin + 1
            observed_rows.append({"iso3": iso3, "year": year, "tfr": details["tfr"]})
            for model in models:
                offset = 0.2 if iso3 == "RUS" else 0.4
                median = details["tfr"] + offset
                forecast_rows.append({
                    "model": model, "iso3": iso3, "origin": origin, "year": year,
                    "q025": median - 0.3, "q10": median - 0.2,
                    "median": median, "q90": median + 0.2, "q975": median + 0.3,
                })
            for age in range(15, 50):
                wpp_rows.append({
                    "iso3": iso3, "year": year, "age": age,
                    "female_exposure_thousands": details["exposure_per_age"],
                })
    observed_path = tmp_path / "observed.csv"
    forecast_path = tmp_path / "forecasts.csv"
    wpp_path = tmp_path / "wpp.csv"
    pd.DataFrame(observed_rows).to_csv(observed_path, index=False)
    pd.DataFrame(forecast_rows).to_csv(forecast_path, index=False)
    pd.DataFrame(wpp_rows).to_csv(wpp_path, index=False)
    return observed_path, forecast_path, wpp_path


def test_common_cohort_requires_four_models_and_all_origins(tmp_path):
    module = load_module()
    observed_path, forecast_path, wpp_path = build_inputs(tmp_path)

    scored, manifest = module.common_observed_cohort(
        pd.read_csv(observed_path),
        pd.read_csv(forecast_path),
        pd.read_csv(wpp_path),
    )

    assert manifest["common_country_origin_year_cells"] == 6
    assert manifest["common_countries"] == 2
    assert len(scored) == 24
    assert set(scored.model) == module.MODELS
    assert set(scored.origin) == {1995, 2000, 2006}


def test_population_weighting_uses_target_year_age_15_to_49_exposure(tmp_path):
    module = load_module()
    observed_path, forecast_path, wpp_path = build_inputs(tmp_path)
    scored, _ = module.common_observed_cohort(
        pd.read_csv(observed_path),
        pd.read_csv(forecast_path),
        pd.read_csv(wpp_path),
    )
    abm = scored.loc[
        scored.model.eq("ABM-reconstruction") & scored.origin.eq(1995)
    ]

    equal = module.score_group(abm, weighted=False)
    weighted = module.score_group(abm, weighted=True)

    assert equal["MAE"] == pytest.approx(0.3)
    assert weighted["MAE"] == pytest.approx(0.38)
    assert weighted["female_exposure_weight_sum_millions"] == pytest.approx(0.35)


def test_detailed_analysis_writes_lead_fertility_and_quantile_tables(tmp_path):
    module = load_module()
    observed_path, forecast_path, wpp_path = build_inputs(tmp_path)
    out = tmp_path / "detailed"
    manifest = module.analyze(observed_path, forecast_path, wpp_path, out)

    assert manifest["common_country_origin_year_cells"] == 6
    assert (out / "scores_equal_country_year.csv").is_file()
    assert (out / "scores_female_exposure_weighted.csv").is_file()
    assert (out / "scores_by_lead.csv").is_file()
    assert (out / "scores_by_fertility_band.csv").is_file()
    assert (out / "quantile_calibration.csv").is_file()
    assert (out / "quantile_calibration_by_lead.csv").is_file()
    lead = pd.read_csv(out / "scores_by_lead.csv")
    assert set(lead["lead"]) == {1}
    bands = pd.read_csv(out / "scores_by_fertility_band.csv")
    assert set(bands["fertility_band"]) == {"low_<1.5", "high_>=2.1"}
    report = (out / "README.md").read_text(encoding="utf-8")
    assert "Female-exposure-weighted scores" in report
    assert "Quantile calibration" in report


def test_common_cohort_fails_on_incomplete_wpp_exposure(tmp_path):
    module = load_module()
    observed_path, forecast_path, wpp_path = build_inputs(tmp_path)
    wpp = pd.read_csv(wpp_path)
    wpp = wpp.loc[~((wpp.iso3 == "RUS") & (wpp.year == 1996) & (wpp.age == 15))]
    with pytest.raises(ValueError, match="lacks positive age-15"):
        module.common_observed_cohort(
            pd.read_csv(observed_path), pd.read_csv(forecast_path), wpp
        )
