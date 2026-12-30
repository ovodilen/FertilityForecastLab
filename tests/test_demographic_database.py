from __future__ import annotations

import pandas as pd

from fertility_lab.demographic_database import (
    _age_sex_observations,
    _apply_update,
    empirical_tfr_observations,
    population_age_tables,
    wpp_indicator_observations,
)


def test_age_sex_observations_converts_thousands_and_keeps_sexes():
    source = pd.DataFrame({
        "ISO3_code": ["TST", "TST"],
        "Location": ["Testland", "Testland"],
        "Time": [2000, 2025],
        "LocTypeName": ["Country/Area", "Country/Area"],
        "AgeGrpStart": [20, 20],
        "PopMale": [1.0, 1.1],
        "PopFemale": [1.2, 1.3],
        "PopTotal": [2.2, 2.4],
    })
    result = _age_sex_observations(
        source,
        prefix="Pop",
        indicator_prefix="population_single_age",
        source_id="un_wpp2024",
        source_release="WPP2024 Medium",
        unit="persons",
        scale=1000.0,
        feature_role="predictor",
    )
    female = result.loc[
        (result["year"] == 2000) & (result["sex"] == "female")
    ].iloc[0]
    future = result.loc[
        (result["year"] == 2025) & (result["sex"] == "female")
    ].iloc[0]
    assert female["value"] == 1200
    assert female["birth_cohort"] == 1980
    assert female["observation_status"] == "model_estimate"
    assert future["observation_status"] == "projection"
    assert future["feature_role"] == "scenario_only"
    assert set(result["sex"]) == {"male", "female", "both"}


def test_population_age_tables_build_pyramids_and_cohorts():
    population = pd.DataFrame({
        "iso3": ["TST"] * 4,
        "geo_name": ["Testland"] * 4,
        "year": [2000] * 4,
        "age": [0, 1, 0, 1],
        "sex": ["female", "female", "male", "male"],
        "value": [100.0, 90.0, 110.0, 95.0],
    })
    pyramid, cohorts = population_age_tables(population)
    female = pyramid.loc[pyramid["sex"] == "female"]
    assert round(female["share_of_sex_population"].sum(), 8) == 1.0
    assert set(cohorts["birth_cohort"]) == {1999, 2000}
    assert cohorts["population"].sum() == 395.0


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
