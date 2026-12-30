from __future__ import annotations

import pandas as pd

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
