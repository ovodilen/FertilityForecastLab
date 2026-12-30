"""Build leakage-aware country/origin/horizon examples for FertilityFusionNet."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable

import duckdb
import numpy as np
import pandas as pd


ORIGIN_KEYS = ["iso3", "loc_id", "origin_year", "feature_year"]
JOIN_KEYS = ["iso3", "loc_id", "origin_year"]
DEFAULT_TFR_LAGS = (1, 2, 3, 5)


def _feature_name(value: str) -> str:
    parts = [
        re.sub(r"[^A-Za-z0-9]+", "_", part).strip("_").lower()
        for part in str(value).split("__")
    ]
    name = "__".join(part for part in parts if part)
    return name or "unnamed"


def _origin_grid(
    targets: pd.DataFrame,
    start_origin_year: int,
    end_origin_year: int,
    horizons: tuple[int, ...],
    feature_lag_years: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    samples = []
    for horizon in horizons:
        frame = targets.copy()
        frame["horizon"] = horizon
        frame["origin_year"] = frame["target_year"] - horizon
        frame = frame.loc[
            frame["origin_year"].between(start_origin_year, end_origin_year)
        ].copy()
        if not frame.empty:
            samples.append(frame)
    if not samples:
        raise ValueError("No empirical target rows fall inside the requested origin/horizon range")

    sample_grid = pd.concat(samples, ignore_index=True)
    sample_grid["feature_year"] = sample_grid["origin_year"] - feature_lag_years
    if not (sample_grid["target_year"] > sample_grid["origin_year"]).all():
        raise AssertionError("Training labels must be strictly after forecast origins")
    if not (sample_grid["feature_year"] < sample_grid["target_year"]).all():
        raise AssertionError("Feature cutoff must precede every target year")

    origins = (
        sample_grid[ORIGIN_KEYS]
        .drop_duplicates()
        .sort_values(ORIGIN_KEYS)
        .reset_index(drop=True)
    )
    return sample_grid, origins


def _query_age_pyramid(
    connection: duckdb.DuckDBPyConnection,
    origins: pd.DataFrame,
) -> pd.DataFrame:
    connection.register("_training_origins", origins)
    try:
        return connection.execute(
            """
            WITH candidates AS (
                SELECT
                    o.iso3, o.loc_id, o.origin_year, o.feature_year,
                    a.year AS source_year, a.age_group,
                    a.population_female, a.population_male, a.population_both,
                    a.share_female, a.share_male, a.share_both,
                    ROW_NUMBER() OVER (
                        PARTITION BY o.iso3, COALESCE(o.loc_id, -1),
                                     o.origin_year, a.age_group
                        ORDER BY a.year DESC
                    ) AS rn
                FROM _training_origins AS o
                JOIN age_pyramid AS a
                  ON a.iso3 = o.iso3
                 AND (o.loc_id IS NOT NULL AND a.loc_id = o.loc_id)
                 AND a.year <= o.feature_year
                 AND a.is_projection = FALSE
            )
            SELECT * EXCLUDE (rn)
            FROM candidates
            WHERE rn = 1
            ORDER BY iso3, loc_id, origin_year, age_group
            """
        ).df()
    finally:
        connection.unregister("_training_origins")


def _query_age_profiles(
    connection: duckdb.DuckDBPyConnection,
    origins: pd.DataFrame,
) -> pd.DataFrame:
    connection.register("_training_origins", origins)
    try:
        return connection.execute(
            """
            WITH candidates AS (
                SELECT
                    o.iso3, o.loc_id, o.origin_year, o.feature_year,
                    a.year AS source_year, a.age,
                    a.asfr_female, a.female_qx,
                    ROW_NUMBER() OVER (
                        PARTITION BY o.iso3, COALESCE(o.loc_id, -1),
                                     o.origin_year, a.age
                        ORDER BY a.year DESC
                    ) AS rn
                FROM _training_origins AS o
                JOIN age_demography AS a
                  ON a.iso3 = o.iso3
                 AND (o.loc_id IS NOT NULL AND a.loc_id = o.loc_id)
                 AND a.year <= o.feature_year
                 AND a.is_projection = FALSE
            )
            SELECT * EXCLUDE (rn)
            FROM candidates
            WHERE rn = 1
            ORDER BY iso3, loc_id, origin_year, age
            """
        ).df()
    finally:
        connection.unregister("_training_origins")


def _query_cohort_sequences(
    connection: duckdb.DuckDBPyConnection,
    origins: pd.DataFrame,
    lookback_years: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build a short historical trajectory for each cohort aged 15-49 at cutoff."""
    connection.register("_training_origins", origins)
    try:
        sequences = connection.execute(
            """
            SELECT
                o.iso3, o.loc_id, o.origin_year, o.feature_year,
                c.birth_cohort,
                o.feature_year - c.birth_cohort AS age_at_feature_year,
                o.feature_year - c.year AS years_before_feature_year,
                c.year AS source_year,
                c.year - c.birth_cohort AS age_at_source_year,
                c.population_female, c.population_male, c.population_both,
                a.asfr_female, a.exposure_female AS female_exposure, a.births_age_female, a.female_qx
            FROM _training_origins AS o
            JOIN cohort_population AS c
              ON c.iso3 = o.iso3
             AND o.loc_id IS NOT NULL
             AND c.loc_id = o.loc_id
             AND c.year BETWEEN o.feature_year - ? AND o.feature_year
             AND c.is_projection = FALSE
            LEFT JOIN age_demography AS a
              ON a.iso3 = c.iso3
             AND a.loc_id = c.loc_id
             AND a.year = c.year
             AND a.age = c.year - c.birth_cohort
             AND a.is_projection = FALSE
            WHERE c.birth_cohort BETWEEN o.feature_year - 49 AND o.feature_year - 15
            ORDER BY o.iso3, o.loc_id, o.origin_year,
                     c.birth_cohort, c.year DESC
            """,
            [lookback_years],
        ).df()
    finally:
        connection.unregister("_training_origins")

    if sequences.empty:
        return sequences, pd.DataFrame()

    sequences["years_before_feature_year"] = (
        pd.to_numeric(sequences["years_before_feature_year"], errors="raise").astype("int16")
    )
    sequences["age_at_feature_year"] = (
        pd.to_numeric(sequences["age_at_feature_year"], errors="raise").astype("int8")
    )
    sequences["age_at_source_year"] = (
        pd.to_numeric(sequences["age_at_source_year"], errors="raise").astype("int8")
    )
    for sex in ("female", "male", "both"):
        population = pd.to_numeric(sequences[f"population_{sex}"], errors="coerce").clip(lower=0)
        sequences[f"log_population_{sex}"] = np.log1p(population)
    sequences["female_share_of_cohort"] = np.divide(
        sequences["population_female"].to_numpy(float),
        sequences["population_both"].to_numpy(float),
        out=np.full(len(sequences), np.nan),
        where=sequences["population_both"].to_numpy(float) > 0,
    )
    sequences["female_to_male_ratio"] = np.divide(
        sequences["population_female"].to_numpy(float),
        sequences["population_male"].to_numpy(float),
        out=np.full(len(sequences), np.nan),
        where=sequences["population_male"].to_numpy(float) > 0,
    )
    for source, target in (
        ("female_exposure", "log_female_exposure"),
        ("births_age_female", "log_births_age_female"),
    ):
        values = pd.to_numeric(sequences[source], errors="coerce").clip(lower=0)
        sequences[target] = np.log1p(values)

    provenance = (
        sequences.groupby(ORIGIN_KEYS, as_index=False)
        .agg(
            source_year_min=("source_year", "min"),
            source_year_max=("source_year", "max"),
            cohort_count=("birth_cohort", "nunique"),
            sequence_rows=("birth_cohort", "size"),
        )
    )
    provenance["source_id"] = "un_wpp2024"
    provenance["feature_family"] = "cohort_trajectory"
    provenance["n_features"] = 12
    return sequences, provenance


def _pivot_profile(
    origins: pd.DataFrame,
    profile: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, list[dict]]:
    features = origins[JOIN_KEYS].drop_duplicates().copy()
    provenance = []
    catalog = []
    key_columns = JOIN_KEYS

    if profile.empty:
        features["wpp_age_profile_year_min"] = np.nan
        features["wpp_age_profile_year_max"] = np.nan
        features["wpp_age_values_available"] = np.nan
        catalog.extend([
            {
                "feature_name": name,
                "source_id": "un_wpp2024",
                "indicator_code": "age_demography",
                "feature_role": "metadata",
                "unit": unit,
                "feature_family": "single_age_profile",
                "transformation": transform,
                "description": description,
            }
            for name, unit, transform, description in (
                ("wpp_age_profile_year_min", "calendar_year", "minimum source year", "Earliest source year used in the age profile"),
                ("wpp_age_profile_year_max", "calendar_year", "maximum source year", "Latest source year used in the age profile"),
                ("wpp_age_values_available", "ages", "count", "Number of single ages available in the selected profile"),
            )
        ])
        return features, pd.DataFrame(), catalog

    age_meta = (
        profile.groupby(key_columns, as_index=False)
        .agg(
            wpp_age_profile_year_min=("source_year", "min"),
            wpp_age_profile_year_max=("source_year", "max"),
            wpp_age_values_available=("age", "nunique"),
        )
    )
    features = features.merge(age_meta, on=key_columns, how="left", validate="one_to_one")
    catalog.extend([
        {
            "feature_name": name,
            "source_id": "un_wpp2024",
            "indicator_code": "age_demography",
            "feature_role": "metadata",
            "unit": unit,
            "feature_family": "single_age_profile",
            "transformation": transform,
            "description": description,
        }
        for name, unit, transform, description in (
            ("wpp_age_profile_year_min", "calendar_year", "minimum source year", "Earliest source year used in the age profile"),
            ("wpp_age_profile_year_max", "calendar_year", "maximum source year", "Latest source year used in the age profile"),
            ("wpp_age_values_available", "ages", "count", "Number of single ages available in the selected profile"),
        )
    ])

    for source_column, prefix, minimum_age, maximum_age, unit, role in (
        ("asfr_female", "wpp_asfr_age", 15, 49, "births_per_woman_year", "target_component"),
        ("female_qx", "wpp_female_qx_age", 0, 100, "probability", "predictor"),
    ):
        subset = profile.loc[
            profile["age"].between(minimum_age, maximum_age)
            & profile[source_column].notna()
        ].copy()
        if subset.empty:
            continue
        wide = subset.pivot_table(
            index=key_columns, columns="age", values=source_column, aggfunc="first"
        )
        wide.columns = [f"{prefix}_{int(age):03d}" for age in wide.columns]
        features = features.merge(
            wide.reset_index(), on=key_columns, how="left", validate="one_to_one"
        )
        available_ages = sorted(subset["age"].dropna().astype(int).unique())
        catalog.extend({
            "feature_name": f"{prefix}_{age:03d}",
            "source_id": "un_wpp2024",
            "indicator_code": source_column,
            "feature_role": role,
            "unit": unit,
            "feature_family": "single_age_profile",
            "transformation": "identity",
            "description": f"{source_column} at single age {age}",
        } for age in available_ages)

        source_years = (
            subset.groupby(ORIGIN_KEYS, as_index=False)
            .agg(
                source_year_min=("source_year", "min"),
                source_year_max=("source_year", "max"),
                age_count=("age", "nunique"),
            )
        )
        source_years["source_id"] = "un_wpp2024"
        source_years["feature_family"] = prefix
        source_years["n_features"] = source_years["age_count"]
        provenance.append(source_years.drop(columns=["age_count"]))

    asfr = profile.loc[
        profile["age"].between(15, 49) & profile["asfr_female"].notna()
    ].copy()
    if not asfr.empty:
        asfr["weighted_age"] = asfr["age"] * asfr["asfr_female"]
        asfr["teen_asfr"] = asfr["asfr_female"].where(asfr["age"].between(15, 19), 0.0)
        asfr["age_35_plus_asfr"] = asfr["asfr_female"].where(asfr["age"].between(35, 49), 0.0)
        summary = asfr.groupby(key_columns, as_index=False).agg(
            _asfr_sum=("asfr_female", "sum"),
            _asfr_n=("age", "nunique"),
            _asfr_weighted_age=("weighted_age", "sum"),
            _asfr_teen=("teen_asfr", "sum"),
            _asfr_35plus=("age_35_plus_asfr", "sum"),
        )
        valid = summary["_asfr_n"] >= 30
        summary["wpp_asfr_implied_tfr"] = summary["_asfr_sum"].where(valid)
        summary["wpp_asfr_mean_age"] = (
            summary["_asfr_weighted_age"] / summary["_asfr_sum"].replace(0, np.nan)
        ).where(valid)
        summary["wpp_asfr_teen_share"] = (
            summary["_asfr_teen"] / summary["_asfr_sum"].replace(0, np.nan)
        ).where(valid)
        summary["wpp_asfr_age_35_plus_share"] = (
            summary["_asfr_35plus"] / summary["_asfr_sum"].replace(0, np.nan)
        ).where(valid)
        summary = summary[key_columns + [
            "wpp_asfr_implied_tfr", "wpp_asfr_mean_age",
            "wpp_asfr_teen_share", "wpp_asfr_age_35_plus_share",
        ]]
        features = features.merge(
            summary, on=key_columns, how="left", validate="one_to_one"
        )
        for feature, unit, description in (
            ("wpp_asfr_implied_tfr", "children_per_woman", "Sum of ASFR ages 15-49; only with at least 30 age values"),
            ("wpp_asfr_mean_age", "years", "ASFR-weighted mean age at birth"),
            ("wpp_asfr_teen_share", "share", "Share of ASFR at ages 15-19"),
            ("wpp_asfr_age_35_plus_share", "share", "Share of ASFR at ages 35-49"),
        ):
            catalog.append({
                "feature_name": feature,
                "source_id": "un_wpp2024",
                "indicator_code": "asfr_female",
                "feature_role": "target_component",
                "unit": unit,
                "feature_family": "fertility_schedule_summary",
                "transformation": "derived_from_historical_asfr",
                "description": description,
            })

    return features, pd.concat(provenance, ignore_index=True) if provenance else pd.DataFrame(), catalog


def _pivot_pyramid(
    origins: pd.DataFrame,
    pyramid: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, list[dict]]:
    features = origins[JOIN_KEYS].drop_duplicates().copy()
    catalog = []
    if pyramid.empty:
        features["wpp_age_pyramid_year"] = np.nan
        catalog.append({
            "feature_name": "wpp_age_pyramid_year",
            "source_id": "un_wpp2024",
            "indicator_code": "age_pyramid",
            "feature_role": "metadata",
            "unit": "calendar_year",
            "feature_family": "age_pyramid",
            "transformation": "source year",
            "description": "Year of the latest historical age pyramid used",
        })
        return features, pd.DataFrame(), catalog

    meta = (
        pyramid.groupby(JOIN_KEYS, as_index=False)
        .agg(wpp_age_pyramid_year=("source_year", "max"))
    )
    features = features.merge(meta, on=JOIN_KEYS, how="left", validate="one_to_one")
    catalog.append({
        "feature_name": "wpp_age_pyramid_year",
        "source_id": "un_wpp2024",
        "indicator_code": "age_pyramid",
        "feature_role": "metadata",
        "unit": "calendar_year",
        "feature_family": "age_pyramid",
        "transformation": "source year",
        "description": "Year of the latest historical age pyramid used",
    })
    age_labels = sorted(pyramid["age_group"].dropna().astype(str).unique())
    for source_column, prefix, unit, transform in (
        ("population_female", "wpp_pyramid_log_female_population", "log_persons", "log1p"),
        ("population_male", "wpp_pyramid_log_male_population", "log_persons", "log1p"),
        ("population_both", "wpp_pyramid_log_total_population", "log_persons", "log1p"),
        ("share_female", "wpp_pyramid_female_share", "share", "identity"),
        ("share_male", "wpp_pyramid_male_share", "share", "identity"),
        ("share_both", "wpp_pyramid_total_share", "share", "identity"),
    ):
        data = pyramid.copy()
        if transform == "log1p":
            data[source_column] = np.log1p(
                pd.to_numeric(data[source_column], errors="coerce").clip(lower=0)
            )
        wide = data.pivot_table(
            index=JOIN_KEYS, columns="age_group", values=source_column, aggfunc="first"
        )
        wide.columns = [
            f"{prefix}__{_feature_name(str(label)).replace('_', '_')}"
            for label in wide.columns
        ]
        features = features.merge(
            wide.reset_index(), on=JOIN_KEYS, how="left", validate="one_to_one"
        )
        catalog.extend({
            "feature_name": f"{prefix}__{_feature_name(label)}",
            "source_id": "un_wpp2024",
            "indicator_code": source_column,
            "feature_role": "predictor",
            "unit": unit,
            "feature_family": "age_pyramid",
            "transformation": transform,
            "description": f"{source_column} for age band {label}",
        } for label in age_labels)
    pyramid_provenance = (
        pyramid.groupby(ORIGIN_KEYS, as_index=False)
        .agg(
            source_year_min=("source_year", "min"),
            source_year_max=("source_year", "max"),
        )
    )
    pyramid_provenance["source_id"] = "un_wpp2024"
    pyramid_provenance["feature_family"] = "age_pyramid"
    pyramid_provenance["n_features"] = len(age_labels) * 6
    return features, pyramid_provenance, catalog


def _query_observation_features(
    connection: duckdb.DuckDBPyConnection,
    origins: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, list[dict]]:
    connection.register("_training_origins", origins)
    try:
        long = connection.execute(
            """
            WITH candidates AS (
                SELECT
                    o.iso3, o.loc_id, o.origin_year, o.feature_year,
                    i.source_id, i.indicator_code, i.value, i.year AS source_year,
                    i.unit, i.category, i.feature_role, i.source_release,
                    i.observation_status,
                    ROW_NUMBER() OVER (
                        PARTITION BY o.iso3, COALESCE(o.loc_id, -1),
                                     o.origin_year, i.source_id, i.indicator_code
                        ORDER BY i.year DESC, i.source_release DESC
                    ) AS rn
                FROM _training_origins AS o
                JOIN observations AS i
                  ON i.iso3 = o.iso3
                 AND (i.loc_id IS NULL OR (o.loc_id IS NOT NULL AND i.loc_id = o.loc_id))
                 AND i.year <= o.feature_year
                 AND i.is_projection = FALSE
                 AND i.age IS NULL
                 AND i.sex IS NULL
                 AND i.age_group IS NULL
                 AND i.feature_role IN ('predictor', 'target_proxy', 'target_component')
            )
            SELECT * EXCLUDE (rn)
            FROM candidates
            WHERE rn = 1
            ORDER BY iso3, loc_id, origin_year, source_id, indicator_code
            """
        ).df()
    finally:
        connection.unregister("_training_origins")

    if long.empty:
        return pd.DataFrame(columns=JOIN_KEYS), pd.DataFrame(), []

    long = long.copy()
    long["feature_role"] = long["feature_role"].astype(str)
    long["feature_name"] = long.apply(
        lambda row: _feature_name(
            ("predictor" if row["feature_role"] == "predictor" else "lagged")
            + "__" + str(row["source_id"]) + "__" + str(row["indicator_code"])
        ),
        axis=1,
    )
    values = long.pivot_table(
        index=JOIN_KEYS, columns="feature_name", values="value", aggfunc="first"
    ).reset_index()
    source_columns = [
        "iso3", "loc_id", "origin_year", "feature_year",
        "source_id", "feature_name", "indicator_code", "feature_role",
        "source_year", "unit", "category", "source_release", "observation_status",
    ]
    provenance = long[source_columns].rename(columns={
        "feature_name": "feature_name",
        "source_year": "source_year_max",
    })
    catalog = []
    for row in long.drop_duplicates("feature_name").itertuples(index=False):
        catalog.append({
            "feature_name": row.feature_name,
            "source_id": row.source_id,
            "indicator_code": row.indicator_code,
            "feature_role": "predictor" if row.feature_role == "predictor" else "lagged_target_proxy",
            "unit": row.unit,
            "feature_family": row.category,
            "transformation": "latest_non_projection_observation_at_or_before_feature_year",
            "description": f"{row.source_id} / {row.indicator_code}; role={row.feature_role}",
        })
    return values, provenance, catalog


def _tfr_history_features(
    origins: pd.DataFrame,
    targets: pd.DataFrame,
    tfr_lags: tuple[int, ...] = DEFAULT_TFR_LAGS,
) -> tuple[pd.DataFrame, pd.DataFrame, list[dict]]:
    def geo_key(iso3: str, loc_id: object) -> tuple[str, int]:
        return (str(iso3), -1 if pd.isna(loc_id) else int(loc_id))

    by_country = {
        geo_key(iso3, loc_id): group.sort_values("target_year")
        .drop_duplicates("target_year").set_index("target_year")
        for (iso3, loc_id), group in targets.groupby(["iso3", "loc_id"], dropna=False)
    }
    records = []
    provenance = []
    for origin in origins.itertuples(index=False):
        key = geo_key(origin.iso3, origin.loc_id)
        series = by_country.get(key)
        row = {
            "iso3": origin.iso3,
            "loc_id": origin.loc_id,
            "origin_year": origin.origin_year,
        }
        if series is None:
            series = pd.DataFrame()
        observed = series.loc[series.index <= origin.feature_year] if not series.empty else series
        if not observed.empty:
            latest_year = int(observed.index.max())
            latest = observed.loc[latest_year]
            row["empirical_tfr_latest_asof"] = float(latest["target_tfr"])
            row["empirical_tfr_latest_year"] = latest_year
            row["empirical_tfr_years_since_latest"] = int(origin.feature_year - latest_year)
            provenance.append({
                "iso3": origin.iso3,
                "loc_id": origin.loc_id,
                "origin_year": origin.origin_year,
                "feature_year": origin.feature_year,
                "source_id": "fertility_lab_empirical_panel",
                "feature_family": "lagged_empirical_tfr",
                "source_year_min": latest_year,
                "source_year_max": latest_year,
                "n_features": 1,
            })
        else:
            row["empirical_tfr_latest_asof"] = np.nan
            row["empirical_tfr_latest_year"] = np.nan
            row["empirical_tfr_years_since_latest"] = np.nan

        for lag in tfr_lags:
            year = int(origin.origin_year - lag)
            value = (
                float(series.loc[year, "target_tfr"])
                if year <= origin.feature_year and not series.empty and year in series.index else np.nan
            )
            row[f"empirical_tfr_lag_{lag}y"] = value
        records.append(row)

    features = pd.DataFrame(records)
    catalog = [
        {
            "feature_name": "empirical_tfr_latest_asof",
            "source_id": "fertility_lab_empirical_panel",
            "indicator_code": "tfr_empirical_annual_median",
            "feature_role": "lagged_target_history",
            "unit": "children_per_woman",
            "feature_family": "lagged_empirical_tfr",
            "transformation": "latest observed TFR at or before feature_year",
            "description": "Most recent empirical TFR available by the feature cutoff",
        },
        {
            "feature_name": "empirical_tfr_latest_year",
            "source_id": "fertility_lab_empirical_panel",
            "indicator_code": "tfr_empirical_annual_median",
            "feature_role": "metadata",
            "unit": "calendar_year",
            "feature_family": "lagged_empirical_tfr",
            "transformation": "source year",
            "description": "Year of empirical_tfr_latest_asof",
        },
        {
            "feature_name": "empirical_tfr_years_since_latest",
            "source_id": "fertility_lab_empirical_panel",
            "indicator_code": "tfr_empirical_annual_median",
            "feature_role": "metadata",
            "unit": "years",
            "feature_family": "lagged_empirical_tfr",
            "transformation": "feature_year minus latest TFR source year",
            "description": "Age of the latest empirical TFR observation",
        },
    ]
    catalog.extend({
        "feature_name": f"empirical_tfr_lag_{lag}y",
        "source_id": "fertility_lab_empirical_panel",
        "indicator_code": "tfr_empirical_annual_median",
        "feature_role": "lagged_target_history",
        "unit": "children_per_woman",
        "feature_family": "lagged_empirical_tfr",
        "transformation": f"exact observation at origin_year - {lag}",
        "description": f"Empirical TFR at {lag} year(s) before forecast origin",
    } for lag in tfr_lags)
    return features, pd.DataFrame(provenance), catalog


def build_training_panel(
    database_path: Path,
    output_dir: Path,
    *,
    start_origin_year: int = 1960,
    end_origin_year: int = 2024,
    horizons: Iterable[int] = range(1, 16),
    feature_lag_years: int = 1,
    tfr_lags: Iterable[int] = DEFAULT_TFR_LAGS,
    cohort_lookback_years: int = 10,
) -> dict:
    """Create one row per country × forecast origin × horizon with empirical TFR labels."""
    database_path = Path(database_path)
    output_dir = Path(output_dir)
    horizons = tuple(sorted(set(int(value) for value in horizons)))
    tfr_lags = tuple(sorted(set(int(value) for value in tfr_lags)))
    if not database_path.is_file():
        raise FileNotFoundError(database_path)
    if not horizons or min(horizons) < 1:
        raise ValueError("All forecast horizons must be positive integers")
    if start_origin_year > end_origin_year:
        raise ValueError("start_origin_year must not exceed end_origin_year")
    if feature_lag_years < 1:
        raise ValueError("feature_lag_years must be at least one year")
    if not tfr_lags or min(tfr_lags) < 1:
        raise ValueError("TFR history lags must be positive")
    if cohort_lookback_years < 1:
        raise ValueError("cohort_lookback_years must be at least one year")

    connection = duckdb.connect(str(database_path), read_only=True)
    try:
        target = connection.execute(
            """
            SELECT iso3, loc_id, geo_name, year AS target_year,
                   value AS target_tfr, source_note AS target_source_note
            FROM target_tfr
            WHERE is_projection = FALSE AND value IS NOT NULL
            ORDER BY iso3, loc_id, year
            """
        ).df()
        if target.empty:
            raise ValueError("target_tfr contains no observed empirical TFR values")
        target["loc_id"] = pd.to_numeric(target["loc_id"], errors="coerce").astype("Int64")
        target["target_year"] = pd.to_numeric(target["target_year"], errors="raise").astype(int)
        target["target_tfr"] = pd.to_numeric(target["target_tfr"], errors="coerce")
        target = target.dropna(subset=["iso3", "target_tfr"]).copy()
        sample_grid, origins = _origin_grid(
            target, start_origin_year, end_origin_year,
            horizons, feature_lag_years,
        )

        age_pyramid = _query_age_pyramid(connection, origins)
        age_profile = _query_age_profiles(connection, origins)
        cohort_sequences, cohort_provenance = _query_cohort_sequences(
            connection, origins, cohort_lookback_years
        )
        observed_features, observed_provenance, observed_catalog = _query_observation_features(
            connection, origins
        )
    finally:
        connection.close()

    profile_features, profile_provenance, profile_catalog = _pivot_profile(
        origins, age_profile
    )
    pyramid_features, pyramid_provenance, pyramid_catalog = _pivot_pyramid(
        origins, age_pyramid
    )
    tfr_features, tfr_provenance, tfr_catalog = _tfr_history_features(
        origins, target, tfr_lags
    )

    features = origins.copy()
    for frame in (
        profile_features, pyramid_features, observed_features, tfr_features
    ):
        if frame.empty:
            continue
        features = features.merge(frame, on=JOIN_KEYS, how="left", validate="one_to_one")

    training = sample_grid.merge(
        features,
        on=ORIGIN_KEYS,
        how="left",
        validate="many_to_one",
    )
    training["target_year"] = pd.to_numeric(training["target_year"], errors="raise").astype(int)
    training["origin_year"] = pd.to_numeric(training["origin_year"], errors="raise").astype(int)
    training["feature_year"] = pd.to_numeric(training["feature_year"], errors="raise").astype(int)
    training["horizon"] = pd.to_numeric(training["horizon"], errors="raise").astype(int)
    training = training.sort_values(
        ["iso3", "origin_year", "horizon"]
    ).reset_index(drop=True)

    if not (training["feature_year"] < training["target_year"]).all():
        raise AssertionError("Leakage check failed: a feature cutoff reaches a target year")
    if not (training["target_year"] == training["origin_year"] + training["horizon"]).all():
        raise AssertionError("Target year does not equal origin plus horizon")

    feature_columns = [
        column for column in training.columns
        if column not in {
            "iso3", "loc_id", "geo_name", "origin_year", "feature_year",
            "target_year", "horizon", "target_tfr", "target_source_note",
        }
    ]
    numeric_features = [
        column for column in feature_columns
        if pd.api.types.is_numeric_dtype(training[column])
    ]
    if not numeric_features:
        raise ValueError("No numeric predictor features were created")
    source_year_max = max(
        [
            int(age_pyramid["source_year"].max()) if not age_pyramid.empty else 0,
            int(age_profile["source_year"].max()) if not age_profile.empty else 0,
            int(cohort_sequences["source_year"].max()) if not cohort_sequences.empty else 0,
            int(observed_provenance["source_year_max"].max()) if not observed_provenance.empty else 0,
            int(tfr_provenance["source_year_max"].max()) if not tfr_provenance.empty else 0,
        ]
    )
    if source_year_max > int(training["feature_year"].max()):
        raise AssertionError("Provenance includes a source year after the feature cutoff")

    cohort_catalog = [
        {
            "feature_name": name,
            "source_id": "un_wpp2024",
            "indicator_code": "cohort_population",
            "feature_role": role,
            "unit": unit,
            "feature_family": "cohort_trajectory",
            "transformation": transform,
            "description": description,
        }
        for name, role, unit, transform, description in (
            ("birth_cohort", "sequence_key", "calendar_year", "year - age", "Birth year identifying the tracked cohort"),
            ("age_at_feature_year", "sequence_coordinate", "years", "feature_year - birth_cohort", "Cohort age at the feature cutoff"),
            ("years_before_feature_year", "sequence_coordinate", "years", "feature_year - source_year", "Sequence step, zero at feature cutoff"),
            ("source_year", "provenance", "calendar_year", "source observation year", "Year of the cohort population observation"),
            ("age_at_source_year", "sequence_coordinate", "years", "source_year - birth_cohort", "Cohort age at each historical sequence step"),
            ("population_female", "supporting_raw", "persons", "identity", "Raw female cohort population before log transform"),
            ("population_male", "supporting_raw", "persons", "identity", "Raw male cohort population before log transform"),
            ("population_both", "supporting_raw", "persons", "identity", "Raw both-sex cohort population before log transform"),
            ("female_exposure", "supporting_raw", "person_years", "identity", "Raw female exposure for the cohort at its age in the source year"),
            ("births_age_female", "supporting_raw", "births", "identity", "Raw estimated births for the cohort at its age in the source year"),
            ("log_population_female", "predictor", "log_persons", "log1p", "Log female population of the tracked cohort"),
            ("log_population_male", "predictor", "log_persons", "log1p", "Log male population of the tracked cohort"),
            ("log_population_both", "predictor", "log_persons", "log1p", "Log both-sex population of the tracked cohort"),
            ("female_share_of_cohort", "predictor", "share", "female / both", "Female share of the cohort population"),
            ("female_to_male_ratio", "predictor", "ratio", "female / male", "Female-to-male population ratio within the cohort"),
            ("asfr_female", "lagged_target_component", "births_per_woman_year", "age-specific fertility at cohort age", "WPP female ASFR for this cohort at its age in the source year"),
            ("female_qx", "predictor", "probability", "age-specific probability", "WPP female qx at the cohort's age in the source year"),
            ("log_female_exposure", "predictor", "log_person_years", "log1p", "Log female population exposure at the cohort's age"),
            ("log_births_age_female", "lagged_target_component", "log_births", "log1p", "Log estimated births from ASFR times female exposure at this cohort age"),
        )
    ]
    catalog = pd.DataFrame(
        profile_catalog + pyramid_catalog + observed_catalog + tfr_catalog + cohort_catalog
    ).drop_duplicates("feature_name", keep="first")
    catalog = catalog.sort_values(["feature_family", "feature_name"]).reset_index(drop=True)
    provenance_frames = [
        frame for frame in (
            profile_provenance, pyramid_provenance,
            cohort_provenance, observed_provenance, tfr_provenance,
        ) if not frame.empty
    ]
    provenance = (
        pd.concat(provenance_frames, ignore_index=True, sort=False)
        if provenance_frames else pd.DataFrame()
    )
    if not provenance.empty:
        if (provenance["source_year_max"] > provenance["feature_year"]).any():
            raise AssertionError("Leakage check failed: provenance exceeds feature_year")

    output_dir.mkdir(parents=True, exist_ok=True)
    panel_path = output_dir / "ffn_training_panel.parquet"
    catalog_path = output_dir / "ffn_feature_catalog.csv"
    provenance_path = output_dir / "ffn_feature_provenance.parquet"
    cohort_path = output_dir / "ffn_cohort_sequences.parquet"
    manifest_path = output_dir / "ffn_training_manifest.json"
    training.to_parquet(panel_path, index=False)
    catalog.to_csv(catalog_path, index=False)
    provenance.to_parquet(provenance_path, index=False)
    cohort_sequences.to_parquet(cohort_path, index=False)

    manifest = {
        "schema_version": "1.0.0",
        "database": str(database_path),
        "panel": str(panel_path),
        "feature_catalog": str(catalog_path),
        "feature_provenance": str(provenance_path),
        "cohort_sequences": str(cohort_path),
        "created_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "target": "Observed empirical annual-median TFR",
        "target_source_id": "fertility_lab_empirical_panel",
        "training_grain": ["iso3", "loc_id", "origin_year", "horizon"],
        "start_origin_year": start_origin_year,
        "end_origin_year": end_origin_year,
        "horizons": list(horizons),
        "feature_lag_years": feature_lag_years,
        "tfr_history_lags": list(tfr_lags),
        "cohort_lookback_years": cohort_lookback_years,
        "cohort_sequence_rows": int(len(cohort_sequences)),
        "cohort_sequence_countries": int(cohort_sequences["iso3"].nunique()) if not cohort_sequences.empty else 0,
        "cohort_count": (
            int(cohort_sequences[["iso3", "loc_id", "origin_year", "birth_cohort"]]
                .drop_duplicates().shape[0])
            if not cohort_sequences.empty else 0
        ),
        "distinct_birth_cohort_years": (
            int(cohort_sequences["birth_cohort"].nunique()) if not cohort_sequences.empty else 0
        ),
        "cohort_sequence_model_input_fields": [
            "age_at_feature_year", "years_before_feature_year", "age_at_source_year",
            "log_population_female", "log_population_male", "log_population_both",
            "female_share_of_cohort", "female_to_male_ratio",
            "asfr_female", "female_qx", "log_female_exposure", "log_births_age_female",
        ],
        "cohort_sequence_raw_support_fields": [
            "population_female", "population_male", "population_both",
            "female_exposure", "births_age_female",
        ],
        "rows": int(len(training)),
        "countries": int(training["iso3"].nunique()),
        "feature_count": int(len(numeric_features)),
        "origin_year_min": int(training["origin_year"].min()),
        "origin_year_max": int(training["origin_year"].max()),
        "target_year_min": int(training["target_year"].min()),
        "target_year_max": int(training["target_year"].max()),
        "source_year_max": source_year_max,
        "projection_rows_used": 0,
        "numeric_feature_columns": numeric_features,
        "feature_catalog_rows": int(len(catalog)),
        "feature_provenance_rows": int(len(provenance)),
        "validation": {
            "feature_year_strictly_before_target_year": True,
            "source_year_never_after_feature_year": True,
            "future_projection_rows_excluded": True,
            "target_uses_empirical_observations_only": True,
            "cohort_sequence_source_year_never_after_feature_year": (
                cohort_sequences.empty
                or bool((cohort_sequences["source_year"] <= cohort_sequences["feature_year"]).all())
            ),
        },
        "historical_vintage_caveat": (
            "WPP historical values are retrospective estimates from the current WPP2024 vintage, "
            "not archived real-time releases. Temporal feature cutoffs prevent year-level leakage "
            "but do not eliminate retrospective-vintage information leakage. Use vintage-aware "
            "evaluation when archived historical releases become available."
        ),
        "local_fertility_overlay": (
            "HFD/HFC local overlay is not automatically mixed into this panel. Age definitions, "
            "period intervals and source-level strata must be harmonized explicitly before use."
        ),
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    return manifest
