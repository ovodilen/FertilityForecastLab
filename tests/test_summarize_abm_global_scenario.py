import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "summarize_abm_global_scenario.py"


def load_module():
    spec = importlib.util.spec_from_file_location("summarize_abm_global_scenario", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_global_scenario_report_covers_all_wpp_areas_and_discloses_fallback():
    module = load_module()
    abm = pd.DataFrame({
        "iso3": ["RUS", "RUS", "ESH", "ESH"],
        "year": [2024, 2025, 2024, 2025],
        "tfr_calibration_source": [
            "empirical_tfr", "empirical_tfr", "wpp_asfr_fallback", "wpp_asfr_fallback",
        ],
    })
    neural = pd.DataFrame({"iso3": ["RUS"], "year": [2024]})
    report, coverage = module.build_report(abm, neural, {"RUS", "ESH"})
    assert "ABM forecasts: 2 territories" in report
    assert "WPP-ASFR fallback territories without observed empirical TFR: 1 (ESH)" in report
    assert "ABM/NeuralTFR common territory cohort: 1" in report
    assert coverage.territories.tolist() == [2, 1]


def test_global_scenario_report_rejects_missing_wpp_territories():
    module = load_module()
    abm = pd.DataFrame({
        "iso3": ["RUS"], "year": [2024], "tfr_calibration_source": ["empirical_tfr"],
    })
    neural = pd.DataFrame({"iso3": ["RUS"], "year": [2024]})
    with pytest.raises(ValueError, match="must cover every WPP area"):
        module.build_report(abm, neural, {"RUS", "ESH"})

def test_global_scenario_report_accepts_and_discloses_hse_rfd_source():
    module = load_module()
    abm = pd.DataFrame({
        "iso3": ["RUS", "RUS", "ESH", "ESH"],
        "year": [2024, 2025, 2024, 2025],
        "tfr_calibration_source": [
            "hse_rfd_asfr_all_births", "hse_rfd_asfr_all_births",
            "wpp_asfr_fallback", "wpp_asfr_fallback",
        ],
    })
    neural = pd.DataFrame({"iso3": ["RUS"], "year": [2024]})
    report, _ = module.build_report(abm, neural, {"RUS", "ESH"})
    assert "HSE RFD all-birth ASFR override: 1 (RUS)" in report
    assert "WPP-ASFR fallback territories without observed empirical TFR: 1 (ESH)" in report



def test_global_scenario_report_handles_missing_direct_neural_forecast():
    module = load_module()
    abm = pd.DataFrame({
        "iso3": ["RUS", "ESH"],
        "year": [2024, 2024],
        "tfr_calibration_source": ["empirical_tfr", "wpp_asfr_fallback"],
    })
    neural = pd.DataFrame({
        "iso3": pd.Series(dtype="object"),
        "year": pd.Series(dtype="int64"),
    })
    report, coverage = module.build_report(abm, neural, {"RUS", "ESH"})
    assert "NeuralTFR direct forecast: 0 territories, 0 rows, unavailable–unavailable." in report
    assert "ABM/NeuralTFR common territory cohort: 0." in report
    assert pd.isna(coverage.iloc[1].first_year)
    assert pd.isna(coverage.iloc[1].last_year)
