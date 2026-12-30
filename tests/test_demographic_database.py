from __future__ import annotations

import zipfile

import duckdb
import pandas as pd

import fertility_lab.demographic_database as database
from fertility_lab.demographic_database import (
    _apply_update,
    _read_age_sex_measure,
    empirical_tfr_observations,
    population_age_tables,
    wpp_indicator_observations,
)


def test_age_sex_measure_converts_thousands_and_keeps_sexes(tmp_path):
    source = tmp_path / "population.csv"
    pd.DataFrame({
        "LocID": [1, 1],
        "ISO3_code": ["TST", "TST"],
        "Location": ["Testland", "Testland"],
        "LocTypeName": ["Country/Area", "Country/Area"],
        "Time": [2000, 2025],
        "AgeGrpStart": [20, 20],
        "Variant": ["Medium", "Medium"],
        "PopMale": [1.0, 1.1],
        "PopFemale": [1.2, 1.3],
        "PopTotal": [2.2, 2.4],
    }).to_csv(source, index=False)
    result = _read_age_sex_measure(
        source, prefix="Pop", output_prefix="population", scale=1000.0
    )
    historical = result.loc[result["year"] == 2000].iloc[0]
    future = result.loc[result["year"] == 2025].iloc[0]
    assert historical["population_female"] == 1200
    assert historical["population_male"] == 1000
    assert historical["population_both"] == 2200
    assert future["population_female"] == 1300
    assert len(result) == 2


def test_age_sex_measure_applies_update_without_variant_column(tmp_path):
    source = tmp_path / "exposure.csv"
    update = tmp_path / "update.csv"
    pd.DataFrame({
        "LocID": [1, 1],
        "ISO3_code": ["TST", "TST"],
        "Location": ["Testland", "Testland"],
        "LocTypeName": ["Country/Area", "Country/Area"],
        "Time": [2024, 2025],
        "AgeGrpStart": [20, 20],
        "Variant": ["Medium", "Medium"],
        "PopMale": [1.0, 1.0],
        "PopFemale": [1.0, 1.0],
        "PopTotal": [2.0, 2.0],
    }).to_csv(source, index=False)
    pd.DataFrame({
        "LocID": [1],
        "ISO3_code": ["TST"],
        "Location": ["Testland"],
        "LocTypeName": ["Country/Area"],
        "Time": [2024],
        "AgeGrpStart": [20],
        "PopMale": [1.1],
        "PopFemale": [1.2],
        "PopTotal": [2.3],
    }).to_csv(update, index=False)
    result = _read_age_sex_measure(
        source, prefix="Pop", output_prefix="exposure", scale=1000.0,
        update_path=update,
    )
    assert result.loc[result["year"] == 2024, "exposure_female"].iloc[0] == 1200
    assert result.loc[result["year"] == 2025, "exposure_female"].iloc[0] == 1000


def test_population_age_tables_build_pyramids_and_cohorts():
    population = pd.DataFrame({
        "iso3": ["TST"] * 4,
        "geo_name": ["Testland"] * 4,
        "year": [2000] * 4,
        "age": [0, 1, 0, 1],
        "birth_cohort": [2000, 1999, 2000, 1999],
        "population_female": [100.0, 90.0, 0.0, 0.0],
        "population_male": [0.0, 0.0, 110.0, 95.0],
        "population_both": [100.0, 90.0, 110.0, 95.0],
    })
    pyramid, cohorts = population_age_tables(population)
    assert round(pyramid["share_female"].sum(), 8) == 1.0
    assert round(pyramid["share_male"].sum(), 8) == 1.0
    assert set(cohorts["birth_cohort"]) == {1999, 2000}
    assert cohorts["population_both"].sum() == 395.0
    assert len(pyramid) == 1


def test_wpp_indicator_observations_tags_estimates_and_projections(tmp_path):
    source = tmp_path / "demo.csv"
    notes = tmp_path / "notes.csv"
    pd.DataFrame({
        "LocID": [1, 1],
        "ISO3_code": ["TST", "TST"],
        "Location": ["Testland", "Testland"],
        "LocTypeName": ["Country/Area", "Country/Area"],
        "Time": [2023, 2024],
        "Variant": ["Medium", "Medium"],
        "TPopulation1July": [100.0, 101.0],
        "TFR": [1.5, 1.4],
    }).to_csv(source, index=False)
    pd.DataFrame({
        "IndicatorCode": ["TPopulation1July", "TFR"],
        "IndicatorName": ["Total population", "Total fertility rate"],
        "Unit": ["thousands", "children per woman"],
    }).to_csv(notes, index=False)
    result, catalog = wpp_indicator_observations(source, notes)
    historical = result.loc[
        (result["indicator_code"] == "TPopulation1July") &
        (result["year"] == 2023)
    ].iloc[0]
    projection = result.loc[
        (result["indicator_code"] == "TFR") &
        (result["year"] == 2024)
    ].iloc[0]
    assert historical["observation_status"] == "model_estimate"
    assert not bool(historical["is_projection"])
    assert projection["observation_status"] == "projection"
    assert projection["feature_role"] == "scenario_only"
    assert "TFR" in set(catalog["indicator_code"])


def test_empirical_tfr_uses_only_observed_rows(tmp_path):
    path = tmp_path / "empirical.csv"
    pd.DataFrame({
        "iso3": ["TST", "TST"],
        "year": [2000, 2001],
        "tfr": [1.7, 1.8],
        "country": ["Testland", "Testland"],
        "is_observed": [True, False],
        "sources": ["HFD", "projection"],
    }).to_csv(path, index=False)
    result = empirical_tfr_observations(path)
    assert len(result) == 1
    assert result.iloc[0]["year"] == 2000
    assert result.iloc[0]["feature_role"] == "target"


def test_apply_update_replaces_only_matching_location_year():
    base = pd.DataFrame({
        "LocID": [1, 1, 2],
        "Time": [2020, 2021, 2020],
        "Value": [10, 11, 20],
    })
    update = pd.DataFrame({
        "LocID": [1],
        "Time": [2021],
        "Value": [12],
    })
    result = _apply_update(base, update, ["LocID", "Time"])
    assert len(result) == 3
    assert result.loc[
        (result["LocID"] == 1) & (result["Time"] == 2021), "Value"
    ].iloc[0] == 12



def test_build_database_writes_age_demography_and_targets(tmp_path, monkeypatch):
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    paths = {}

    indicator_path = raw_dir / "indicators.csv"
    pd.DataFrame({
        "LocID": [1, 1],
        "ISO3_code": ["TST", "TST"],
        "Location": ["Testland", "Testland"],
        "LocTypeName": ["Country/Area", "Country/Area"],
        "Time": [2000, 2024],
        "Variant": ["Medium", "Medium"],
        "TFR": [1.5, 1.4],
        "Births": [100.0, 95.0],
        "Deaths": [50.0, 52.0],
    }).to_csv(indicator_path, index=False)
    paths["indicators"] = indicator_path

    notes_path = raw_dir / "notes.csv"
    pd.DataFrame({
        "IndicatorCode": ["TFR", "Births", "Deaths"],
        "IndicatorName": ["Total fertility rate", "Births", "Deaths"],
        "Unit": ["children per woman", "thousands", "thousands"],
    }).to_csv(notes_path, index=False)
    paths["indicator_notes"] = notes_path

    def age_file(name, year, prefix, values):
        path = raw_dir / name
        row = {
            "LocID": 1,
            "ISO3_code": "TST",
            "Location": "Testland",
            "LocTypeName": "Country/Area",
            "Time": year,
            "AgeGrpStart": 20,
            "Variant": "Medium",
            **{f"{prefix}{sex}": value for sex, value in values.items()},
        }
        pd.DataFrame([row]).to_csv(path, index=False)
        return path

    for measure, prefix, values in (
        ("population", "Pop", {"Male": 50.0, "Female": 60.0, "Total": 110.0}),
        ("deaths", "Death", {"Male": 0.1, "Female": 0.2, "Total": 0.3}),
        ("exposure", "Pop", {"Male": 45.0, "Female": 55.0, "Total": 100.0}),
    ):
        for period, year in (("past", 2000), ("future", 2024)):
            key = f"{measure}_{period}"
            paths[key] = age_file(f"{key}.csv", year, prefix, values)

    update_zip = raw_dir / "updates.zip"
    with zipfile.ZipFile(update_zip, "w"):
        pass
    paths["update"] = update_zip

    wpp_panel = raw_dir / "asfr.csv"
    pd.DataFrame({
        "loc_id": [1, 1],
        "iso3": ["TST", "TST"],
        "year": [2000, 2024],
        "age": [20, 20],
        "asfr_per_woman_year": [0.1, 0.09],
        "female_qx": [0.002, 0.0018],
    }).to_csv(wpp_panel, index=False)

    empirical = raw_dir / "empirical.csv"
    pd.DataFrame({
        "iso3": ["TST"],
        "year": [2000],
        "tfr": [1.6],
        "country": ["Testland"],
        "is_observed": [True],
        "sources": ["national statistics"],
    }).to_csv(empirical, index=False)

    monkeypatch.setattr(
        database,
        "download_wpp_files",
        lambda _raw_dir, timeout=180: (
            paths, [{"source_id": "un_wpp2024", "asset": "fixture", "sha256": "abc"}]
        ),
    )
    monkeypatch.setattr(
        database,
        "world_bank_observations",
        lambda **_kwargs: (
            pd.DataFrame(columns=database.BASE_OBSERVATION_COLUMNS), []
        ),
    )

    db_path = tmp_path / "database" / "fertility.duckdb"
    manifest = database.build_database(
        raw_dir=raw_dir,
        db_path=db_path,
        empirical_tfr_path=empirical,
        wpp_panel_path=wpp_panel,
        start_year=1960,
        end_year=2026,
    )
    assert manifest["counts"]["age_demography_rows"] == 2
    assert manifest["counts"]["empirical_tfr_observations"] == 1

    connection = duckdb.connect(str(db_path), read_only=True)
    try:
        historical = connection.execute(
            """
            SELECT population_female, deaths_female, exposure_female,
                   death_rate_per_1000_person_years_female,
                   asfr_female, births_age_female, female_qx, is_projection
            FROM age_demography WHERE year = 2000
            """
        ).fetchone()
        projected = connection.execute(
            "SELECT is_projection FROM age_demography WHERE year = 2024"
        ).fetchone()[0]
        target_count = connection.execute("SELECT COUNT(*) FROM target_tfr").fetchone()[0]
        assert historical[0] == 60000
        assert historical[1] == 200
        assert historical[2] == 55000
        assert abs(historical[3] - (200 / 55000 * 1000)) < 1e-10
        assert historical[4] == 0.1
        assert historical[5] == 5500
        assert historical[6] == 0.002
        assert historical[7] is False
        assert projected is True
        assert target_count == 1
    finally:
        connection.close()



def test_age_pyramid_and_cohorts_keep_projection_status_separate():
    age = pd.DataFrame({
        "iso3": ["TST", "TST"],
        "geo_name": ["Testland", "Testland"],
        "year": [2024, 2024],
        "age": [20, 21],
        "birth_cohort": [2004, 2003],
        "population_female": [100.0, 110.0],
        "population_male": [100.0, 110.0],
        "population_both": [200.0, 220.0],
        "is_projection": [False, True],
        "observation_status": ["model_estimate", "projection"],
        "feature_role": ["predictor", "scenario_only"],
    })
    pyramid, cohorts = population_age_tables(age)
    assert len(pyramid) == 2
    assert set(pyramid["observation_status"]) == {"model_estimate", "projection"}
    assert set(cohorts["feature_role"]) == {"predictor", "scenario_only"}



def test_pyramid_shares_are_separate_for_distinct_location_ids():
    age = pd.DataFrame({
        "loc_id": [1, 1, 2, 2],
        "iso3": ["TST"] * 4,
        "geo_name": ["Testland A", "Testland A", "Testland B", "Testland B"],
        "year": [2000] * 4,
        "age": [0, 5, 0, 5],
        "birth_cohort": [2000, 1995, 2000, 1995],
        "population_female": [10.0, 30.0, 90.0, 10.0],
        "population_male": [10.0, 30.0, 90.0, 10.0],
        "population_both": [20.0, 60.0, 180.0, 20.0],
        "is_projection": [False] * 4,
        "observation_status": ["model_estimate"] * 4,
        "feature_role": ["predictor"] * 4,
    })
    pyramid, _ = population_age_tables(age)
    a = pyramid.loc[pyramid["loc_id"] == 1, "share_female"].sum()
    b = pyramid.loc[pyramid["loc_id"] == 2, "share_female"].sum()
    assert a == 1.0
    assert b == 1.0
