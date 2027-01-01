import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "summarize_pilot.py"


def load_module():
    spec = importlib.util.spec_from_file_location("summarize_pilot", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_pooled_score_group_calculates_point_and_interval_metrics():
    module = load_module()
    frame = pd.DataFrame({
        "iso3": ["RUS", "CHN"],
        "tfr": [1.4, 1.1],
        "median": [1.5, 1.0],
        "q025": [1.0, 0.7],
        "q10": [1.2, 0.9],
        "q90": [1.8, 1.2],
        "q975": [1.9, 1.3],
    })
    score = module.score_group(frame)
    assert score["n_country_years"] == 2
    assert score["n_countries"] == 2
    assert score["MAE"] == pytest.approx(0.1)
    assert score["RMSE"] == pytest.approx(0.1)
    assert score["coverage_80"] == 1.0
    assert score["coverage_95"] == 1.0


def test_country_score_table_is_fresh_and_uses_common_country_rows():
    module = load_module()
    frame = pd.DataFrame({
        "model": ["ABM", "ABM", "ABM", "Neural", "Neural", "Neural"],
        "iso3": ["RUS", "RUS", "USA", "RUS", "RUS", "USA"],
        "tfr": [1.4, 1.2, 1.8, 1.4, 1.2, 1.8],
        "median": [1.5, 1.0, 1.7, 1.4, 1.3, 1.9],
    })

    result = module.country_score_table(frame)

    assert list(result.columns) == [
        "model", "iso3", "n_country_years", "MAE", "RMSE", "bias"
    ]
    abm_rus = result.loc[(result.model == "ABM") & (result.iso3 == "RUS")].iloc[0]
    assert abm_rus.n_country_years == 2
    assert abm_rus.MAE == pytest.approx(0.15)
    assert abm_rus.bias == pytest.approx(-0.05)
    assert len(result) == 4


def test_data_pilot_artifact_allowlist_excludes_stale_report_snapshots():
    workflow = (ROOT / ".github" / "workflows" / "data-pilot.yml").read_text(
        encoding="utf-8"
    )

    assert "reports/pilot/**" not in workflow
    assert "reports/pilot/README.md" in workflow
    assert "reports/pilot/common-cohort-scores.csv" in workflow
    assert "reports/pilot/country-scores.csv" in workflow
    assert "reports/pilot/paired_comparisons.csv" in workflow


def test_pilot_report_semantics_describe_person_count_fixed_state_run():
    module = load_module()
    event, state = module.abm_semantics_description(
        "person-count", "fixed-country-origin"
    )

    assert "real person counts" in event
    assert "sampled once per country/origin" in state
    assert "do not include uncertainty in its latent composition" in state


def test_pilot_report_semantics_identify_legacy_weighted_representation():
    module = load_module()
    event, state = module.abm_semantics_description(
        "weighted-representative", "resampled-per-replicate"
    )

    assert "weighted-representative event mechanism" in event
    assert "re-sampled within each event replicate" in state
