import importlib.util
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "summarize_longrun.py"


def load_module():
    spec = importlib.util.spec_from_file_location("summarize_longrun", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_longrun_summary_accepts_abm_reconstruction_and_ihme_95_percent_only(tmp_path):
    module = load_module()
    rows = []
    for year in module.MILESTONES:
        for model in module.MODELS_AT_MILESTONE[year]:
            for iso3 in ("RUS", "CHN"):
                ihme = model == "IHME GBD 2021"
                rows.append({
                    "model": model, "iso3": iso3, "origin": module.ORIGINS[model], "year": year,
                    "q025": 1.0, "q10": None if ihme else 1.1, "median": 1.2,
                    "q90": None if ihme else 1.3, "q975": 1.4,
                })
    forecasts = pd.DataFrame(rows)
    module.validate_forecasts(forecasts)

    wpp = pd.DataFrame({
        "iso3": ["RUS", "CHN"], "year": [2023, 2023], "age": [25, 25],
        "female_exposure_thousands": [1000.0, 500.0],
    })
    wpp_path = tmp_path / "wpp.csv"
    wpp.to_csv(wpp_path, index=False)
    summary, pairwise, coverage = module.summarize_milestones(forecasts, wpp_path)

    assert set(summary.model) == {"ABM-reconstruction", "BayesTFR", "NeuralTFR", "PooledSplineQR", "IHME GBD 2021"}
    assert set(summary.loc[summary.year == 2038, "comparison"]) == {"five-way"}
    assert set(summary.loc[summary.year > 2038, "comparison"]) == {"three-way"}
    assert len(pairwise) == 19
    assert coverage.common_countries.tolist() == [2, 2, 2, 2]
    assert summary.loc[summary.model == "ABM-reconstruction", "origin"].eq(2023).all()
