"""Leakage-safe, horizon-banded quantile ensemble for fertility forecasts."""
from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd
from scipy.optimize import minimize

BASE_MODELS = ("NeuralTFR", "PooledSplineQR", "ABM")
STACK_MODEL = "FertilityForecastStack"
QUANTILE_COLUMNS = ("q025", "q10", "central", "q90", "q975")
HORIZON_BANDS = ((1, 5), (6, 10), (11, 15))


def _canonical_model_names(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    result["model"] = result["model"].replace({"ABM-reconstruction": "ABM"})
    return result


def historical_forecast_wide(
    forecasts: pd.DataFrame,
    observed: pd.DataFrame,
) -> pd.DataFrame:
    """Make one row per country/origin/target with all base forecasts and truth."""
    required = {"model", "iso3", "origin", "year", "median"}
    missing = required - set(forecasts.columns)
    if missing:
        raise ValueError(f"historical forecasts lack columns: {sorted(missing)}")
    required_observed = {"iso3", "year", "tfr"}
    missing_observed = required_observed - set(observed.columns)
    if missing_observed:
        raise ValueError(f"observed panel lacks columns: {sorted(missing_observed)}")

    source = _canonical_model_names(forecasts)
    source = source.loc[source.model.isin(BASE_MODELS), [
        "model", "iso3", "origin", "year", "median"
    ]].copy()
    for column in ("origin", "year"):
        source[column] = pd.to_numeric(source[column], errors="raise").astype(int)
    source["median"] = pd.to_numeric(source["median"], errors="coerce")
    if source.duplicated(["model", "iso3", "origin", "year"]).any():
        raise ValueError("duplicate historical base-model forecast rows")

    wide = source.pivot(
        index=["iso3", "origin", "year"], columns="model", values="median"
    ).reset_index()
    if set(BASE_MODELS) - set(wide.columns):
        raise ValueError("historical forecast set must contain all three base models")

    truth = observed.copy()
    if "is_observed" in truth:
        truth = truth.loc[
            truth.is_observed.astype(str).str.lower().isin({"true", "1"})
        ]
    truth["year"] = pd.to_numeric(truth.year, errors="raise").astype(int)
    truth["tfr"] = pd.to_numeric(truth.tfr, errors="coerce")
    truth = truth.dropna(subset=["tfr"]).groupby(
        ["iso3", "year"], as_index=False
    ).tfr.median()

    wide = wide.merge(
        truth, on=["iso3", "year"], how="inner", validate="many_to_one"
    )
    wide = wide.dropna(subset=[*BASE_MODELS, "tfr"]).copy()
    finite = np.isfinite(wide.loc[:, [*BASE_MODELS, "tfr"]]).all(axis=1)
    return wide.loc[finite].reset_index(drop=True)


def _fit_weights(
    sample: pd.DataFrame,
    *,
    regularization: float = 0.005,
) -> np.ndarray:
    if sample.empty:
        raise ValueError("cannot fit ensemble weights on an empty sample")
    matrix = sample.loc[:, BASE_MODELS].to_numpy(dtype=float)
    target = sample.tfr.to_numpy(dtype=float)
    if not np.isfinite(matrix).all() or not np.isfinite(target).all():
        raise ValueError("ensemble training sample contains non-finite values")

    counts = sample.groupby("iso3").iso3.transform("size").to_numpy(dtype=float)
    sample_weights = 1.0 / counts
    sample_weights *= len(sample) / sample_weights.sum()
    center = np.full(len(BASE_MODELS), 1.0 / len(BASE_MODELS))

    def objective(weights: np.ndarray) -> float:
        errors = matrix @ weights - target
        point_loss = np.average(np.abs(errors), weights=sample_weights)
        shrinkage = regularization * np.square(weights - center).sum()
        return float(point_loss + shrinkage)

    result = minimize(
        objective,
        center,
        method="SLSQP",
        bounds=[(0.0, 1.0)] * len(BASE_MODELS),
        constraints=[{"type": "eq", "fun": lambda weights: float(weights.sum() - 1.0)}],
        options={"maxiter": 1000, "ftol": 1e-12},
    )
    if not result.success or not np.isfinite(result.x).all():
        raise RuntimeError(f"ensemble weight optimization failed: {result.message}")
    weights = np.clip(result.x, 0.0, 1.0)
    weights /= weights.sum()
    return weights


def fit_horizon_weights(
    historical: pd.DataFrame,
    forecast_origin: int,
    *,
    min_rows: int = 150,
    min_countries: int = 30,
    regularization: float = 0.005,
) -> dict:
    """Fit simplex weights using only targets observed strictly before forecast origin."""
    required = {"iso3", "origin", "year", "tfr", *BASE_MODELS}
    missing = required - set(historical.columns)
    if missing:
        raise ValueError(f"historical wide panel lacks columns: {sorted(missing)}")

    train = historical.loc[
        (historical.origin < int(forecast_origin))
        & (historical.year < int(forecast_origin))
        & (historical.year > historical.origin)
    ].copy()
    if train.empty:
        raise ValueError(f"no historical training outcomes before origin={forecast_origin}")
    global_weights = _fit_weights(train, regularization=regularization)

    bands: dict[str, dict] = {}
    for lower, upper in HORIZON_BANDS:
        name = f"{lower}-{upper}"
        subset = train.loc[(train.year - train.origin).between(lower, upper)]
        enough_data = (
            len(subset) >= min_rows and subset.iso3.nunique() >= min_countries
        )
        selected = (
            _fit_weights(subset, regularization=regularization)
            if enough_data
            else global_weights
        )
        bands[name] = {
            "weights": {
                model: float(weight)
                for model, weight in zip(BASE_MODELS, selected, strict=True)
            },
            "training_rows": int(len(subset)),
            "training_countries": int(subset.iso3.nunique()),
            "fallback_to_global": not enough_data,
        }

    return {
        "model": STACK_MODEL,
        "version": "0.1.0",
        "forecast_origin": int(forecast_origin),
        "training_rows": int(len(train)),
        "training_countries": int(train.iso3.nunique()),
        "training_origin_min": int(train.origin.min()),
        "training_origin_max": int(train.origin.max()),
        "training_target_year_max": int(train.year.max()),
        "training_target_year_strictly_before_origin": bool(
            train.year.max() < int(forecast_origin)
        ),
        "weight_objective": "country-balanced MAE with L2 shrinkage toward equal weights",
        "regularization": float(regularization),
        "global_weights": {
            model: float(weight)
            for model, weight in zip(BASE_MODELS, global_weights, strict=True)
        },
        "horizon_bands": bands,
    }


def _weights_for_horizon(manifest: dict, horizon: int) -> np.ndarray:
    for lower, upper in HORIZON_BANDS:
        if lower <= horizon <= upper:
            record = manifest["horizon_bands"][f"{lower}-{upper}"]
            weights = record["weights"]
            return np.asarray([weights[model] for model in BASE_MODELS], dtype=float)
    raise ValueError(f"forecast horizon {horizon} is outside the supported 1–15 year range")


def blend_forecasts(
    forecasts: pd.DataFrame,
    weight_manifest: dict,
) -> tuple[pd.DataFrame, dict]:
    """Blend available base quantiles, renormalizing weights for explicit fallbacks.

    Complete three-model rows use the learned weights. Rows with one or two
    available base forecasts remain usable; their weights are renormalized over
    available components and the component list is recorded.
    """
    required = {"model", "iso3", "loc_id", "origin", "year", *QUANTILE_COLUMNS}
    missing = required - set(forecasts.columns)
    if missing:
        raise ValueError(f"current forecasts lack columns: {sorted(missing)}")

    source = _canonical_model_names(forecasts)
    source = source.loc[source.model.isin(BASE_MODELS)].copy()
    if source.empty:
        raise ValueError("no base-model forecasts were supplied for the stack")
    source["origin"] = pd.to_numeric(source.origin, errors="raise").astype(int)
    source["year"] = pd.to_numeric(source.year, errors="raise").astype(int)
    if set(source.origin.unique()) != {int(weight_manifest["forecast_origin"])}:
        raise ValueError("current base-model forecasts do not share the configured origin")

    keys = ["iso3", "loc_id", "origin", "year"]
    if source.duplicated(["model", *keys]).any():
        raise ValueError("duplicate current base-model forecast rows")

    quantiles = {
        column: source.pivot(index=keys, columns="model", values=column)
        .reindex(columns=list(BASE_MODELS))
        for column in QUANTILE_COLUMNS
    }
    key_index = quantiles["central"].index
    availability = np.ones((len(key_index), len(BASE_MODELS)), dtype=bool)
    matrices: dict[str, np.ndarray] = {}
    for column, wide in quantiles.items():
        values = wide.to_numpy(dtype=float)
        matrices[column] = values
        availability &= np.isfinite(values)

    usable_rows = availability.any(axis=1)
    if not usable_rows.any():
        raise ValueError("no country-year has at least one complete base-model forecast")

    selected_index = key_index[usable_rows]
    result = pd.DataFrame(list(selected_index), columns=keys)
    horizons = result.year.to_numpy(dtype=int) - result.origin.to_numpy(dtype=int)
    if (horizons < 1).any() or (horizons > 15).any():
        raise ValueError("stack forecasts must have horizons between 1 and 15 years")

    available = availability[usable_rows]
    learned = np.vstack([
        _weights_for_horizon(weight_manifest, int(horizon)) for horizon in horizons
    ])
    row_weights = learned * available
    sums = row_weights.sum(axis=1, keepdims=True)
    zero_weight_fallback = sums[:, 0] <= 1e-12
    if zero_weight_fallback.any():
        row_weights[zero_weight_fallback] = available[zero_weight_fallback].astype(float)
        sums = row_weights.sum(axis=1, keepdims=True)
    row_weights /= sums

    for column, matrix in matrices.items():
        values = matrix[usable_rows]
        result[column] = np.einsum("ij,ij->i", np.nan_to_num(values), row_weights)

    component_count = available.sum(axis=1)
    result["component_count"] = component_count.astype(int)
    result["components_used"] = [
        ";".join(
            model for model, present in zip(BASE_MODELS, row, strict=True) if present
        )
        for row in available
    ]
    result["model"] = STACK_MODEL
    result["release"] = (
        f"{STACK_MODEL} v0.1.0; learned horizon-banded quantile barycenter"
    )
    result = result[
        [
            "model", "release", *keys, "component_count",
            "components_used", *QUANTILE_COLUMNS,
        ]
    ]

    matrix = result.loc[:, list(QUANTILE_COLUMNS)].to_numpy(dtype=float)
    if not np.isfinite(matrix).all() or (matrix[:, 1:] < matrix[:, :-1]).any():
        raise ValueError("stacked quantiles are non-finite or crossing")
    if (matrix < 0).any():
        raise ValueError("stacked TFR forecasts must be non-negative")

    coverage = {
        "available_base_rows_by_model": {
            model: int(
                source.loc[source.model.eq(model), ["iso3", "year"]]
                .drop_duplicates().shape[0]
            )
            for model in BASE_MODELS
        },
        "stack_rows": int(len(result)),
        "stack_countries": int(result.iso3.nunique()),
        "rows_by_component_count": {
            str(count): int((component_count == count).sum())
            for count in range(1, len(BASE_MODELS) + 1)
        },
        "countries_by_component_count": {
            str(count): int(
                result.loc[result.component_count.eq(count), "iso3"].nunique()
            )
            for count in range(1, len(BASE_MODELS) + 1)
        },
        "zero_weight_fallback_rows": int(zero_weight_fallback.sum()),
    }
    return result, coverage


def historical_rolling_validation(
    historical_forecasts: pd.DataFrame,
    observed: pd.DataFrame,
    origins: Iterable[int] = (2000, 2006),
) -> pd.DataFrame:
    """Evaluate the stack at later origins using only earlier observed outcomes."""
    wide = historical_forecast_wide(historical_forecasts, observed)
    rows: list[dict] = []
    for origin in origins:
        manifest = fit_horizon_weights(wide, int(origin))
        current = _canonical_model_names(historical_forecasts)
        current["origin"] = pd.to_numeric(current.origin, errors="raise").astype(int)
        current = current.loc[
            current.model.isin(BASE_MODELS) & current.origin.eq(int(origin))
        ].copy()
        current = current.rename(columns={"median": "central"})
        stack, _ = blend_forecasts(current, manifest)
        truth = observed.copy()
        if "is_observed" in truth:
            truth = truth.loc[
                truth.is_observed.astype(str).str.lower().isin({"true", "1"})
            ]
        truth = truth.loc[truth.year > int(origin), ["iso3", "year", "tfr"]]
        truth["tfr"] = pd.to_numeric(truth.tfr, errors="coerce")
        truth = truth.dropna().groupby(["iso3", "year"], as_index=False).tfr.median()
        base = current[["model", "iso3", "year", "central"]].copy()
        combined = pd.concat(
            [base, stack[["model", "iso3", "year", "central"]]], ignore_index=True
        )
        common = set.intersection(*[
            set(map(tuple, part[["iso3", "year"]].to_numpy()))
            for _, part in combined.groupby("model")
        ])
        cohort = pd.DataFrame(sorted(common), columns=["iso3", "year"])
        scored = combined.merge(cohort, on=["iso3", "year"], how="inner")
        scored = scored.merge(truth, on=["iso3", "year"], how="inner")
        for model, part in scored.groupby("model"):
            error = part.central.to_numpy(float) - part.tfr.to_numpy(float)
            rows.append({
                "origin": int(origin),
                "model": model,
                "n_cells": int(len(part)),
                "n_countries": int(part.iso3.nunique()),
                "MAE": float(np.mean(np.abs(error))),
                "RMSE": float(np.sqrt(np.mean(np.square(error)))),
                "bias": float(np.mean(error)),
            })
    return pd.DataFrame(rows)


def historical_country_bootstrap(
    historical_forecasts: pd.DataFrame,
    observed: pd.DataFrame,
    origins: Iterable[int] = (2000, 2006),
    *,
    replicates: int = 5000,
    seed: int = 1234,
) -> pd.DataFrame:
    """Paired country-cluster bootstrap for the stack against each base model."""
    if replicates < 100:
        raise ValueError("at least 100 bootstrap replicates are required")
    rng = np.random.default_rng(seed)
    wide = historical_forecast_wide(historical_forecasts, observed)
    source = _canonical_model_names(historical_forecasts)
    source["origin"] = pd.to_numeric(source.origin, errors="raise").astype(int)
    rows: list[dict] = []
    truth = observed.copy()
    if "is_observed" in truth:
        truth = truth.loc[
            truth.is_observed.astype(str).str.lower().isin({"true", "1"})
        ]
    truth["year"] = pd.to_numeric(truth.year, errors="raise").astype(int)
    truth["tfr"] = pd.to_numeric(truth.tfr, errors="coerce")
    truth = truth.dropna(subset=["tfr"]).groupby(
        ["iso3", "year"], as_index=False
    ).tfr.median()

    for origin in origins:
        manifest = fit_horizon_weights(wide, int(origin))
        current = source.loc[
            source.model.isin(BASE_MODELS) & source.origin.eq(int(origin))
        ].copy()
        current = current.rename(columns={"median": "central"})
        stack, _ = blend_forecasts(current, manifest)
        base = current[["model", "iso3", "year", "central"]].copy()
        combined = pd.concat([
            base, stack[["model", "iso3", "year", "central"]]
        ], ignore_index=True)
        common = set.intersection(*[
            set(map(tuple, part[["iso3", "year"]].to_numpy()))
            for _, part in combined.groupby("model")
        ])
        if not common:
            continue
        cohort = pd.DataFrame(sorted(common), columns=["iso3", "year"])
        scored = combined.merge(cohort, on=["iso3", "year"], how="inner")
        scored = scored.merge(
            truth.loc[truth.year.gt(int(origin))], on=["iso3", "year"], how="inner"
        )
        scored["error"] = scored.central - scored.tfr
        country = scored.groupby(["model", "iso3"]).agg(
            country_mae=("error", lambda values: float(np.mean(np.abs(values)))),
            country_rmse=(
                "error", lambda values: float(np.sqrt(np.mean(np.square(values))))
            ),
        ).reset_index()
        mae_wide = country.pivot(index="iso3", columns="model", values="country_mae")
        rmse_wide = country.pivot(index="iso3", columns="model", values="country_rmse")
        active = [model for model in BASE_MODELS if model in mae_wide.columns]
        for model in active:
            paired = mae_wide[[STACK_MODEL, model]].dropna()
            if paired.empty:
                continue
            mae_delta = (paired[STACK_MODEL] - paired[model]).to_numpy(float)
            rmse_pair = rmse_wide[[STACK_MODEL, model]].dropna()
            rmse_delta = (rmse_pair[STACK_MODEL] - rmse_pair[model]).to_numpy(float)
            mae_samples = mae_delta[
                rng.integers(0, len(mae_delta), size=(replicates, len(mae_delta)))
            ].mean(axis=1)
            rmse_samples = rmse_delta[
                rng.integers(0, len(rmse_delta), size=(replicates, len(rmse_delta)))
            ].mean(axis=1)
            rows.append({
                "origin": int(origin),
                "baseline_model": model,
                "n_countries": int(len(mae_delta)),
                "stack_minus_baseline_country_macro_mae": float(mae_delta.mean()),
                "mae_ci95_low": float(np.quantile(mae_samples, 0.025)),
                "mae_ci95_high": float(np.quantile(mae_samples, 0.975)),
                "bootstrap_probability_stack_lower_mae": float(np.mean(mae_samples < 0)),
                "stack_minus_baseline_country_macro_rmse": float(rmse_delta.mean()),
                "rmse_ci95_low": float(np.quantile(rmse_samples, 0.025)),
                "rmse_ci95_high": float(np.quantile(rmse_samples, 0.975)),
                "bootstrap_probability_stack_lower_rmse": float(np.mean(rmse_samples < 0)),
            })
    return pd.DataFrame(rows)



def historical_country_holdout_validation(
    historical_forecasts: pd.DataFrame,
    observed: pd.DataFrame,
    origins: Iterable[int] = (2000, 2006),
    *,
    holdout_fraction: float = 0.20,
    seed: int = 1234,
    bootstrap_replicates: int = 5000,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Validate global stack weights on countries excluded from weight fitting."""
    if not 0.0 < holdout_fraction < 1.0:
        raise ValueError("holdout_fraction must be between zero and one")
    if bootstrap_replicates < 100:
        raise ValueError("at least 100 bootstrap replicates are required")
    origins = tuple(int(origin) for origin in origins)

    wide = historical_forecast_wide(historical_forecasts, observed)
    countries = np.asarray(sorted(wide.iso3.unique()))
    if len(countries) < 3:
        raise ValueError("country holdout validation requires at least three countries")
    rng = np.random.default_rng(seed)
    holdout_count = max(1, int(round(len(countries) * holdout_fraction)))
    holdout_countries = sorted(rng.permutation(countries)[:holdout_count].tolist())
    training_countries = sorted(set(countries) - set(holdout_countries))
    training = wide.loc[wide.iso3.isin(training_countries)].copy()

    source = _canonical_model_names(historical_forecasts)
    source["origin"] = pd.to_numeric(source.origin, errors="raise").astype(int)
    truth = observed.copy()
    if "is_observed" in truth:
        truth = truth.loc[
            truth.is_observed.astype(str).str.lower().isin({"true", "1"})
        ]
    truth["year"] = pd.to_numeric(truth.year, errors="raise").astype(int)
    truth["tfr"] = pd.to_numeric(truth.tfr, errors="coerce")
    truth = truth.dropna(subset=["tfr"]).groupby(
        ["iso3", "year"], as_index=False
    ).tfr.median()
    truth = truth.loc[truth.iso3.isin(holdout_countries)]

    score_rows: list[dict] = []
    comparison_rows: list[dict] = []
    for origin in origins:
        weight_manifest = fit_horizon_weights(training, origin)
        current = source.loc[
            source.model.isin(BASE_MODELS)
            & source.origin.eq(origin)
            & source.iso3.isin(holdout_countries)
        ].copy()
        current = current.rename(columns={"median": "central"})
        stack, _ = blend_forecasts(current, weight_manifest)
        base = current[["model", "iso3", "year", "central"]].copy()
        combined = pd.concat(
            [base, stack[["model", "iso3", "year", "central"]]],
            ignore_index=True,
        )
        model_keys = [
            set(map(tuple, block[["iso3", "year"]].to_numpy()))
            for _, block in combined.groupby("model")
        ]
        common = set.intersection(*model_keys)
        if not common:
            raise ValueError(f"no common country-held-out cohort at origin={origin}")
        cohort = pd.DataFrame(sorted(common), columns=["iso3", "year"])
        scored = combined.merge(cohort, on=["iso3", "year"], validate="many_to_one")
        scored = scored.merge(
            truth.loc[truth.year.gt(origin)],
            on=["iso3", "year"],
            how="inner",
            validate="many_to_one",
        )
        if scored.empty:
            raise ValueError(f"no observed country-held-out outcomes at origin={origin}")
        scored["error"] = scored.central - scored.tfr
        scored["abs_error"] = scored.error.abs()
        scored["squared_error"] = scored.error.pow(2)
        country = scored.groupby(["model", "iso3"]).agg(
            country_mae=("abs_error", "mean"),
            country_rmse=(
                "squared_error", lambda values: float(np.sqrt(values.mean()))
            ),
        ).reset_index()
        for model, block in scored.groupby("model"):
            country_block = country.loc[country.model.eq(model)]
            score_rows.append({
                "origin": origin,
                "model": model,
                "n_cells": int(len(block)),
                "n_countries": int(block.iso3.nunique()),
                "MAE": float(block.abs_error.mean()),
                "RMSE": float(np.sqrt(block.squared_error.mean())),
                "bias": float(block.error.mean()),
                "country_macro_MAE": float(country_block.country_mae.mean()),
                "country_macro_RMSE": float(country_block.country_rmse.mean()),
            })

        mae_wide = country.pivot(index="iso3", columns="model", values="country_mae")
        rmse_wide = country.pivot(index="iso3", columns="model", values="country_rmse")
        required_models = [STACK_MODEL, *BASE_MODELS]
        paired_countries = mae_wide.dropna(subset=required_models).index
        mae_wide = mae_wide.loc[paired_countries]
        rmse_wide = rmse_wide.loc[paired_countries]
        if len(paired_countries) < 2:
            raise ValueError(f"fewer than two paired held-out countries at origin={origin}")
        boot_rng = np.random.default_rng(seed + origin)
        for model in BASE_MODELS:
            mae_delta = (mae_wide[STACK_MODEL] - mae_wide[model]).to_numpy(float)
            rmse_delta = (rmse_wide[STACK_MODEL] - rmse_wide[model]).to_numpy(float)
            mae_samples = mae_delta[
                boot_rng.integers(
                    0, len(mae_delta), size=(bootstrap_replicates, len(mae_delta))
                )
            ].mean(axis=1)
            rmse_samples = rmse_delta[
                boot_rng.integers(
                    0, len(rmse_delta), size=(bootstrap_replicates, len(rmse_delta))
                )
            ].mean(axis=1)
            comparison_rows.append({
                "origin": origin,
                "baseline_model": model,
                "n_countries": int(len(mae_delta)),
                "stack_minus_baseline_country_macro_mae": float(mae_delta.mean()),
                "mae_ci95_low": float(np.quantile(mae_samples, 0.025)),
                "mae_ci95_high": float(np.quantile(mae_samples, 0.975)),
                "bootstrap_probability_stack_lower_mae": float(np.mean(mae_samples < 0)),
                "stack_minus_baseline_country_macro_rmse": float(rmse_delta.mean()),
                "rmse_ci95_low": float(np.quantile(rmse_samples, 0.025)),
                "rmse_ci95_high": float(np.quantile(rmse_samples, 0.975)),
                "bootstrap_probability_stack_lower_rmse": float(np.mean(rmse_samples < 0)),
            })

    split_manifest = {
        "holdout_fraction_requested": float(holdout_fraction),
        "holdout_seed": int(seed),
        "training_countries": training_countries,
        "holdout_countries": holdout_countries,
        "training_country_count": int(len(training_countries)),
        "holdout_country_count": int(len(holdout_countries)),
        "bootstrap_replicates": int(bootstrap_replicates),
        "origins": list(origins),
    }
    return pd.DataFrame(score_rows), pd.DataFrame(comparison_rows), split_manifest
