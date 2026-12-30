from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd

from fertility_lab.training_panel import build_training_panel


def make_database(path):
    observations = []
    def add_observation(year, code, value, role, source, projection=False):
        observations.append({
            "iso3": "TST",
            "loc_id": 1,
            "geo_name": "Testland",
            "year": year,
            "age": None,
            "sex": None,
            "birth_cohort": None,
            "age_group": None,
            "indicator_code": code,
            "value": value,
            "unit": "children_per_woman" if code == "SP.DYN.TFRT.IN" else "index",
            "category": "fertility" if "TFR" in code else "economy",
            "source_id": source,
            "source_release": "fixture",
            "observation_status": "projection" if projection else "observed",
            "is_projection": projection,
            "feature_role": role,
            "source_note": "fixture",
        })

    for year, value in [(1999, 10.0), (2000, 20.0), (2001, 999.0)]:
        add_observation(year, "NY.GDP.PCAP.PP.KD", value, "predictor", "world_bank_wdi")
    for year, value in [(1999, 2.2), (2000, 2.0), (2001, 9.0)]:
        add_observation(year, "SP.DYN.TFRT.IN", value, "target_proxy", "world_bank_wdi")
    add_observation(2000, "future_wpp_projection", 12345.0, "predictor", "un_wpp2024", True)

    for year, value in [(1999, 2.2), (2000, 2.0), (2001, 1.8), (2002, 1.7), (2003, 1.6)]:
        observations.append({
            "iso3": "TST",
            "loc_id": 1,
            "geo_name": "Testland",
            "year": year,
            "age": None,
            "sex": None,
            "birth_cohort": None,
            "age_group": None,
            "indicator_code": "tfr_empirical_annual_median",
            "value": value,
            "unit": "children_per_woman",
            "category": "fertility",
            "source_id": "fertility_lab_empirical_panel",
            "source_release": "fixture",
            "observation_status": "observed_compilation",
            "is_projection": False,
            "feature_role": "target",
            "source_note": "fixture",
        })

    obs = pd.DataFrame(observations)
    age_rows = []
    for year, projection in [(1999, False), (2000, False), (2001, True)]:
        for age in range(0, 101):
            age_rows.append({
                "iso3": "TST",
                "loc_id": 1,
                "geo_name": "Testland",
                "year": year,
                "age": age,
                "birth_cohort": year - age,
                "population_female": 1000.0 + age,
                "population_male": 1050.0 + age,
                "population_both": 2050.0 + 2 * age,
                "deaths_female": 2.0,
                "exposure_female": 900.0 + age,
                "death_rate_per_1000_person_years_female": 2.0 / (900.0 + age) * 1000,
                "female_qx": 0.005 + age / 100000,
                "asfr_female": 0.01 * (year - 1998) if 15 <= age <= 49 else np.nan,
                "births_age_female": (
                    0.01 * (year - 1998) * (900.0 + age)
                    if 15 <= age <= 49 else np.nan
                ),
                "is_projection": projection,
                "observation_status": "projection" if projection else "model_estimate",
                "feature_role": "scenario_only" if projection else "predictor",
            })
    age_demography = pd.DataFrame(age_rows)

    pyramid_rows = []
    for year, projection in [(1999, False), (2000, False), (2001, True)]:
        for start, label, female, male in [
            (0, "00-04", 500.0, 520.0),
            (15, "15-19", 450.0, 470.0),
            (20, "20-24", 430.0, 440.0),
            (100, "100+", 10.0, 5.0),
        ]:
            pyramid_rows.append({
                "iso3": "TST",
                "loc_id": 1,
                "geo_name": "Testland",
                "year": year,
                "age_group_start": start,
                "age_group": label,
                "population_female": female + year - 1999,
                "population_male": male + year - 1999,
                "population_both": female + male + 2 * (year - 1999),
                "share_female": 0.2,
                "share_male": 0.2,
                "share_both": 0.2,
                "is_projection": projection,
                "observation_status": "projection" if projection else "model_estimate",
                "feature_role": "scenario_only" if projection else "predictor",
            })
    age_pyramid = pd.DataFrame(pyramid_rows)
    cohort_population = age_demography[
        [
            "iso3", "loc_id", "geo_name", "year", "birth_cohort",
            "population_female", "population_male", "population_both",
            "is_projection", "observation_status", "feature_role",
        ]
    ].copy()

    connection = duckdb.connect(str(path))
    try:
        connection.register("_obs", obs)
        connection.execute("CREATE TABLE observations AS SELECT * FROM _obs")
        connection.unregister("_obs")
        connection.register("_age", age_demography)
        connection.execute("CREATE TABLE age_demography AS SELECT * FROM _age")
        connection.unregister("_age")
        connection.register("_pyramid", age_pyramid)
        connection.execute("CREATE TABLE age_pyramid AS SELECT * FROM _pyramid")
        connection.unregister("_pyramid")
        connection.register("_cohorts", cohort_population)
        connection.execute("CREATE TABLE cohort_population AS SELECT * FROM _cohorts")
        connection.unregister("_cohorts")
        connection.execute("""
            CREATE VIEW target_tfr AS
            SELECT * FROM observations
            WHERE indicator_code = 'tfr_empirical_annual_median'
        """)
    finally:
        connection.close()


def test_training_panel_uses_only_pre_origin_features_and_future_empirical_labels(tmp_path):
    database = tmp_path / "demography.duckdb"
    make_database(database)
    output = tmp_path / "training"

    manifest = build_training_panel(
        database,
        output,
        start_origin_year=2001,
        end_origin_year=2001,
        horizons=[1, 2],
        feature_lag_years=1,
    )
    panel = pd.read_parquet(output / "ffn_training_panel.parquet")
    cohort_sequences = pd.read_parquet(output / "ffn_cohort_sequences.parquet")
    assert len(panel) == 2
    assert set(panel["target_year"]) == {2002, 2003}
    assert set(panel["target_tfr"]) == {1.7, 1.6}
    assert set(panel["feature_year"]) == {2000}
    assert (panel["target_year"] > panel["origin_year"]).all()

    row = panel.loc[panel["horizon"] == 1].iloc[0]
    assert row["predictor__world_bank_wdi__ny_gdp_pcap_pp_kd"] == 20.0
    assert row["lagged__world_bank_wdi__sp_dyn_tfrt_in"] == 2.0
    assert row["empirical_tfr_latest_asof"] == 2.0
    assert row["empirical_tfr_lag_1y"] == 2.0
    assert row["empirical_tfr_lag_2y"] == 2.2
    assert row["wpp_asfr_age_015"] == 0.02
    assert np.isclose(row["wpp_asfr_implied_tfr"], 0.7, atol=1e-12)
    assert row["wpp_pyramid_log_female_population__00_04"] == np.log1p(501.0)
    assert "predictor__un_wpp2024__future_wpp_projection" not in panel.columns
    assert not any("target_tfr" == column for column in panel.columns if column.startswith("predictor"))
    assert manifest["projection_rows_used"] == 0
    assert manifest["rows"] == 2
    assert manifest["cohort_sequence_rows"] == 70
    assert manifest["cohort_count"] == 70
    assert manifest["distinct_birth_cohort_years"] == 35
    assert set(cohort_sequences["years_before_feature_year"]) == {0, 1}
    assert set(cohort_sequences["age_at_feature_year"]) == set(range(15, 50))
    assert cohort_sequences["source_year"].max() == 2000
    assert (cohort_sequences["source_year"] <= cohort_sequences["feature_year"]).all()
    fertility_row = cohort_sequences.loc[
        (cohort_sequences["age_at_feature_year"] == 15)
        & (cohort_sequences["source_year"] == 2000)
    ].iloc[0]
    assert fertility_row["asfr_female"] == 0.02
    assert fertility_row["female_qx"] == 0.00515
    assert fertility_row["female_exposure"] == 915.0
    assert np.isclose(fertility_row["births_age_female"], 18.3, atol=1e-12)
    assert np.isclose(fertility_row["log_female_exposure"], np.log1p(915.0))
    assert np.isclose(fertility_row["log_births_age_female"], np.log1p(18.3))

    provenance = pd.read_parquet(output / "ffn_feature_provenance.parquet")
    assert (provenance["source_year_max"] <= provenance["feature_year"]).all()
    assert provenance["source_year_max"].max() == 2000


def test_training_panel_respects_feature_lag_for_target_history(tmp_path):
    database = tmp_path / "demography.duckdb"
    make_database(database)
    output = tmp_path / "training"

    build_training_panel(
        database,
        output,
        start_origin_year=2001,
        end_origin_year=2001,
        horizons=[1],
        feature_lag_years=2,
    )
    panel = pd.read_parquet(output / "ffn_training_panel.parquet")
    row = panel.iloc[0]
    assert row["feature_year"] == 1999
    # origin-1 is later than the declared feature cutoff and must not enter.
    assert pd.isna(row["empirical_tfr_lag_1y"])
    assert row["empirical_tfr_lag_2y"] == 2.2
    assert row["empirical_tfr_latest_asof"] == 2.2
    assert row["predictor__world_bank_wdi__ny_gdp_pcap_pp_kd"] == 10.0


def test_training_panel_rejects_zero_horizon_and_zero_feature_lag(tmp_path):
    database = tmp_path / "demography.duckdb"
    make_database(database)
    with np.testing.assert_raises(ValueError):
        build_training_panel(database, tmp_path / "bad", horizons=[0])
    with np.testing.assert_raises(ValueError):
        build_training_panel(database, tmp_path / "bad", feature_lag_years=0)
