import importlib.util
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run_abm_scenarios.py"


def load_module():
    spec = importlib.util.spec_from_file_location("run_abm_scenarios", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_longrun_abm_scenario_uses_future_wpp_mortality(tmp_path):
    module = load_module()
    rows = []
    for year in range(2019, 2026):
        for age in range(101):
            asfr = 0.05 * (1.0 - abs(age - 28) / 40) if 15 <= age <= 49 else float("nan")
            rows.append({
                "loc_id": 643,
                "iso3": "RUS",
                "country": "Russian Federation",
                "year": year,
                "age": age,
                "female_population_thousands": 12.0,
                "female_exposure_thousands": 10.0,
                "female_qx": 0.01,
                "asfr_per_woman_year": asfr,
            })
    panel = pd.DataFrame(rows)
    observed = pd.DataFrame({
        "iso3": ["RUS"] * 5,
        "year": [2019, 2020, 2021, 2022, 2023],
        "tfr": [1.6, 1.55, 1.5, 1.45, 1.4],
    })
    out = module.run_scenarios(
        panel=panel,
        observed=observed,
        countries=["RUS"],
        origin=2023,
        horizon=2,
        replicates=2,
        agents_per_age=4,
        seed=7,
        config_path=ROOT / "configs" / "abm_priors.json",
    )
    assert list(out.year) == [2024, 2025]
    assert set(out.model) == {"ABM-reconstruction"}
    assert set(out.iso3) == {"RUS"}
    assert (out.q025 <= out["median"]).all()
    assert (out["median"] <= out.q975).all()



def test_longrun_abm_defaults_to_all_wpp_areas_and_marks_missing_empirical_tfr():
    module = load_module()
    rows = []
    for code, loc_id in [("RUS", 643), ("ESH", 732)]:
        for year in range(2019, 2026):
            for age in range(101):
                asfr = 0.05 * (1.0 - abs(age - 28) / 40) if 15 <= age <= 49 else float("nan")
                rows.append({
                    "loc_id": loc_id, "iso3": code, "country": code, "year": year,
                    "age": age, "female_population_thousands": 12.0,
                    "female_exposure_thousands": 10.0,
                    "female_qx": 0.01, "asfr_per_woman_year": asfr,
                })
    panel = pd.DataFrame(rows)
    observed = pd.DataFrame({
        "iso3": ["RUS"] * 5,
        "year": [2019, 2020, 2021, 2022, 2023],
        "tfr": [1.6, 1.55, 1.5, 1.45, 1.4],
    })
    out = module.run_scenarios(
        panel=panel, observed=observed, countries=None, origin=2023,
        horizon=2, replicates=2, agents_per_age=4, seed=7,
        config_path=ROOT / "configs" / "abm_priors.json",
    )
    assert set(out.iso3) == {"RUS", "ESH"}
    assert set(out.loc[out.iso3 == "RUS", "tfr_calibration_source"]) == {"empirical_tfr"}
    assert set(out.loc[out.iso3 == "ESH", "tfr_calibration_source"]) == {"wpp_asfr_fallback"}
    assert out.groupby("iso3").size().to_dict() == {"ESH": 2, "RUS": 2}

def test_longrun_abm_uses_hse_rfd_schedule_for_russia_only(tmp_path):
    module = load_module()
    rows = []
    for year in range(2019, 2026):
        for age in range(101):
            asfr = 0.04 if 15 <= age <= 49 else float("nan")
            rows.append({
                "loc_id": 643,
                "iso3": "RUS",
                "country": "Russian Federation",
                "year": year,
                "age": age,
                "female_population_thousands": 12.0,
                "female_exposure_thousands": 10.0,
                "female_qx": 0.01,
                "asfr_per_woman_year": asfr,
            })
    panel = pd.DataFrame(rows)
    observed = pd.DataFrame({
        "iso3": ["RUS"] * 5,
        "year": [2019, 2020, 2021, 2022, 2023],
        "tfr": [1.6, 1.55, 1.5, 1.45, 1.4],
    })
    rfd_path = tmp_path / "russia_hse_rfd_asfr.csv"
    pd.DataFrame({
        "year": list(range(2019, 2024)),
        **{f"age_{age}": [0.03] * 5 for age in range(15, 50)},
    }).to_csv(rfd_path, index=False)

    out = module.run_scenarios(
        panel=panel,
        observed=observed,
        countries=["RUS"],
        origin=2023,
        horizon=1,
        replicates=2,
        agents_per_age=4,
        seed=7,
        config_path=ROOT / "configs" / "abm_priors.json",
        russia_rfd_asfr=rfd_path,
    )

    assert out.iso3.tolist() == ["RUS"]
    assert out.tfr_calibration_source.tolist() == ["hse_rfd_asfr_all_births"]
