from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

torch = pytest.importorskip("torch")

from fertility_lab.ffn_training import (
    _conformal_interval_calibration,
    _make_residual_targets,
    train_fertility_fusion_net,
)


FEATURES = [
    "wpp_asfr_age_015",
    "wpp_female_qx_age_015",
    "wpp_pyramid_female_share__00_04",
    "empirical_tfr_latest_asof",
]
SEQUENCE_FIELDS = [
    "age_at_feature_year",
    "years_before_feature_year",
    "age_at_source_year",
    "log_population_female",
    "log_population_male",
    "log_population_both",
    "female_share_of_cohort",
    "female_to_male_ratio",
    "asfr_female",
    "female_qx",
    "log_female_exposure",
    "log_births_age_female",
]


def make_training_artifacts(directory):
    directory.mkdir(parents=True, exist_ok=True)
    panel_rows = []
    sequence_rows = []
    origins = [1980, 1985, 1989, 1990, 1991, 1994, 1995, 1996, 2000, 2004, 2005, 2006, 2010]
    for country_index in range(10):
        iso3 = f"T{country_index:02d}"
        loc_id = country_index + 1
        for origin_year in origins:
            feature_year = origin_year - 1
            base = {
                "iso3": iso3,
                "loc_id": loc_id,
                "geo_name": f"Testland {country_index}",
                "origin_year": origin_year,
                "feature_year": feature_year,
                "wpp_asfr_age_015": 0.08 + country_index * 0.001 + origin_year * 0.00001,
                "wpp_female_qx_age_015": 0.004 + country_index * 0.0001,
                "wpp_pyramid_female_share__00_04": 0.48 + country_index * 0.001,
                "empirical_tfr_latest_asof": 1.8 + country_index * 0.01,
            }
            for horizon in range(1, 16):
                target_year = origin_year + horizon
                panel_rows.append({
                    **base,
                    "horizon": horizon,
                    "target_year": target_year,
                    "target_tfr": 2.2 - 0.0008 * target_year + country_index * 0.01,
                    "target_source_note": "synthetic observed fixture",
                })
            for age_at_feature_year in range(15, 50):
                birth_cohort = feature_year - age_at_feature_year
                for years_before in range(0, 3):
                    source_year = feature_year - years_before
                    age_at_source = age_at_feature_year - years_before
                    asfr = 0.08 if 15 <= age_at_source <= 49 else np.nan
                    exposure = 100.0 + age_at_source
                    births = asfr * exposure if np.isfinite(asfr) else np.nan
                    sequence_rows.append({
                        "iso3": iso3,
                        "loc_id": loc_id,
                        "origin_year": origin_year,
                        "feature_year": feature_year,
                        "birth_cohort": birth_cohort,
                        "age_at_feature_year": age_at_feature_year,
                        "years_before_feature_year": years_before,
                        "source_year": source_year,
                        "age_at_source_year": age_at_source,
                        "log_population_female": np.log1p(500 + age_at_source),
                        "log_population_male": np.log1p(520 + age_at_source),
                        "log_population_both": np.log1p(1020 + 2 * age_at_source),
                        "female_share_of_cohort": 0.49,
                        "female_to_male_ratio": 0.96,
                        "asfr_female": asfr,
                        "female_qx": 0.005 + age_at_source * 0.00001,
                        "female_exposure": exposure,
                        "births_age_female": births,
                        "log_female_exposure": np.log1p(exposure),
                        "log_births_age_female": np.log1p(births) if np.isfinite(births) else np.nan,
                    })

    panel_path = directory / "ffn_training_panel.parquet"
    cohort_path = directory / "ffn_cohort_sequences.parquet"
    manifest_path = directory / "ffn_training_manifest.json"
    pd.DataFrame(panel_rows).to_parquet(panel_path, index=False)
    pd.DataFrame(sequence_rows).to_parquet(cohort_path, index=False)
    manifest_path.write_text(json.dumps({
        "numeric_feature_columns": FEATURES,
        "cohort_lookback_years": 2,
        "projection_rows_used": 0,
        "validation": {
            "feature_year_strictly_before_target_year": True,
            "source_year_never_after_feature_year": True,
            "future_projection_rows_excluded": True,
            "target_uses_empirical_observations_only": True,
            "cohort_sequence_source_year_never_after_feature_year": True,
        },
    }), encoding="utf-8")
    return panel_path, cohort_path, manifest_path


def test_end_to_end_training_writes_weights_forecasts_and_metrics(tmp_path):
    panel, cohort, panel_manifest = make_training_artifacts(tmp_path / "input")
    output = tmp_path / "full"

    manifest = train_fertility_fusion_net(
        panel,
        cohort,
        panel_manifest,
        output,
        seed=7,
        epochs=1,
        batch_size=8,
        patience=1,
        use_cohort=True,
    )

    forecasts = pd.read_csv(output / "ffn_test_forecasts.csv")
    metrics = pd.read_csv(output / "ffn_test_metrics_by_horizon.csv")
    assert manifest["model_name"] == "FertilityFusionNet"
    assert manifest["use_cohort_encoder"] is True
    assert manifest["training_target_end_year"] == 1990
    assert manifest["validation_target_end_year"] == 2005
    assert manifest["temporal_test_target_cells"] > 0
    assert manifest["country_holdout_test_target_cells"] > 0
    assert manifest["target_transform"] == "future_tfr_minus_latest_observed_tfr_at_feature_cutoff"
    assert manifest["interval_calibration"]["method"] == "horizonwise_split_conformal"
    assert manifest["interval_calibration"]["fit_split"] == "validation"
    assert manifest["interval_calibration"]["test_labels_used_for_calibration"] is False
    assert len(manifest["interval_calibration"]["adjustments"]) == 15
    assert manifest["split_target_year_ranges"]["train"] == {"min": 1981, "max": 1990}
    assert manifest["split_target_year_ranges"]["validation"] == {"min": 1991, "max": 2005}
    assert manifest["split_target_year_ranges"]["temporal_test"] == {"min": 2006, "max": 2025}
    assert manifest["split_origin_year_ranges"]["train"] == {"min": 1980, "max": 1989}
    assert manifest["split_origin_year_ranges"]["validation"] == {"min": 1990, "max": 2004}
    assert manifest["split_origin_year_ranges"]["temporal_test"] == {"min": 2005, "max": 2010}
    assert (forecasts[["q025", "q10", "median", "q90", "q975"]] >= 0).all().all()
    assert (forecasts["q025"] <= forecasts["q10"]).all()
    assert (forecasts["q10"] <= forecasts["median"]).all()
    assert (forecasts["median"] <= forecasts["q90"]).all()
    assert (forecasts["q90"] <= forecasts["q975"]).all()
    assert {"temporal_test", "country_holdout_test"} == set(metrics["split"])
    assert manifest["model_weights_sha256"]
    assert (output / "fertility_fusion_net.pt").is_file()
    assert (output / "ffn_model_manifest.json").is_file()


def test_static_only_ablation_uses_identical_country_and_time_split(tmp_path):
    panel, cohort, panel_manifest = make_training_artifacts(tmp_path / "input")
    full = train_fertility_fusion_net(
        panel, cohort, panel_manifest, tmp_path / "full",
        seed=17, epochs=1, batch_size=8, patience=1, use_cohort=True,
    )
    static = train_fertility_fusion_net(
        panel, cohort, panel_manifest, tmp_path / "static",
        seed=17, epochs=1, batch_size=8, patience=1, use_cohort=False,
    )
    assert full["heldout_countries"] == static["heldout_countries"]
    assert full["training_target_cells"] == static["training_target_cells"]
    assert full["validation_target_cells"] == static["validation_target_cells"]
    assert static["use_cohort_encoder"] is False
    assert static["model_name"] == "FertilityFusionNet_static_only"



def test_residual_targets_use_persistence_and_zero_only_for_missing_baseline():
    targets = np.array([[2.0, 2.2], [1.5, np.nan]], dtype=np.float32)
    baseline = np.array([1.8, np.nan], dtype=np.float32)

    residual, baseline_for_model = _make_residual_targets(targets, baseline)

    np.testing.assert_allclose(baseline_for_model, np.array([1.8, 0.0], dtype=np.float32))
    np.testing.assert_allclose(residual[0], np.array([0.2, 0.4], dtype=np.float32), atol=1e-6)
    assert residual[1, 0] == pytest.approx(1.5)
    assert np.isnan(residual[1, 1])



def test_conformal_interval_calibration_uses_only_validation_rows_and_preserves_order():
    predictions = np.tile(
        np.array([0.5, 1.0, 1.5, 2.0, 2.5], dtype=np.float32),
        (5, 1, 1),
    )
    targets = np.array([[0.0], [1.5], [3.0], [1.5], [1000.0]], dtype=np.float32)
    validation_mask = np.array([[True], [True], [True], [True], [False]])

    calibrated, adjustments = _conformal_interval_calibration(
        predictions, targets, validation_mask
    )

    assert adjustments[0]["validation_n"] == 4
    assert adjustments[0]["delta_80"] == pytest.approx(1.0)
    assert adjustments[0]["delta_95"] == pytest.approx(0.5)
    assert np.array_equal(calibrated[:, 0, 2], predictions[:, 0, 2])
    assert np.all(calibrated[:, 0, 0] <= calibrated[:, 0, 1])
    assert np.all(calibrated[:, 0, 1] <= calibrated[:, 0, 2])
    assert np.all(calibrated[:, 0, 2] <= calibrated[:, 0, 3])
    assert np.all(calibrated[:, 0, 3] <= calibrated[:, 0, 4])
    assert calibrated[0, 0, 1] == pytest.approx(0.0)
    assert calibrated[0, 0, 3] == pytest.approx(3.0)
    assert calibrated[0, 0, 0] == pytest.approx(0.0)
    assert calibrated[0, 0, 4] == pytest.approx(3.0)
