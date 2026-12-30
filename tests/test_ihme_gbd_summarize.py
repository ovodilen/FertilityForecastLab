import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "summarize_longrun.py"


def load_module():
    spec = importlib.util.spec_from_file_location("summarize_longrun", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def synthetic_forecasts(module):
    rows = []
    for year in module.MILESTONES:
        models = module.MODELS_AT_MILESTONE[year]
        for model in models:
            for index, iso3 in enumerate(["RUS", "CHN"]):
                origin = module.ORIGINS[model]
                median = 1.2 + index * .5 + (0.03 if model == "IHME GBD 2021" else 0.0)
                rows.append({
                    "model": model, "iso3": iso3, "origin": origin, "year": year,
                    "q025": median - .2, "q10": None if model == "IHME GBD 2021" else median - .1,
                    "median": median,
                    "q90": None if model == "IHME GBD 2021" else median + .1,
                    "q975": median + .2,
                })
    return pd.DataFrame(rows)


def write_wpp_panel(path: Path):
    rows = []
    for iso3, exposure in [("RUS", 10.0), ("CHN", 20.0)]:
        for age in range(15, 50):
            rows.append({
                "iso3": iso3, "year": 2023, "age": age,
                "female_exposure_thousands": exposure,
            })
    pd.DataFrame(rows).to_csv(path, index=False)


def test_milestone_summary_compares_five_models_then_three_models(tmp_path):
    module = load_module()
    forecast = synthetic_forecasts(module)
    panel = tmp_path / "wpp.csv"
    write_wpp_panel(panel)

    summary, pairwise, coverage = module.summarize_milestones(forecast, panel)

    assert set(summary.loc[summary.year == 2038, "model"]) == module.MODELS_AT_MILESTONE[2038]
    assert set(summary.loc[summary.year == 2050, "model"]) == module.MODELS_AT_MILESTONE[2050]
    assert coverage.set_index("year").loc[2038, "comparison"] == "five-way"
    assert coverage.set_index("year").loc[2100, "comparison"] == "three-way"
    assert summary.common_countries.eq(2).all()
    assert len(pairwise.loc[pairwise.year == 2038]) == 10
    assert len(pairwise.loc[pairwise.year == 2050]) == 3
    assert pairwise.loc[
        (pairwise.year == 2038)
        & (pairwise.model_a == "IHME GBD 2021")
        & (pairwise.model_b == "NeuralTFR"),
        "mean_country_difference_a_minus_b",
    ].iloc[0] == pytest.approx(.03)


def test_milestone_summary_does_not_compare_neuraltfr_after_2038(tmp_path):
    module = load_module()
    forecast = synthetic_forecasts(module)
    panel = tmp_path / "wpp.csv"
    write_wpp_panel(panel)

    summary, _, _ = module.summarize_milestones(forecast, panel)

    later_models = set(summary.loc[summary.year == 2100, "model"])
    assert "NeuralTFR" not in later_models
    assert "PooledSplineQR" not in later_models
    assert later_models == {"ABM-reconstruction", "BayesTFR", "IHME GBD 2021"}


def test_milestone_summary_rejects_missing_ihme_comparator(tmp_path):
    module = load_module()
    forecast = synthetic_forecasts(module)
    forecast = forecast.loc[
        ~((forecast.year == 2038) & (forecast.model == "IHME GBD 2021"))
    ].copy()
    panel = tmp_path / "wpp.csv"
    write_wpp_panel(panel)

    with pytest.raises(ValueError, match="expected models"):
        module.summarize_milestones(forecast, panel)
