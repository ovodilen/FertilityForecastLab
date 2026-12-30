"""Train and evaluate FertilityFusionNet on the leakage-aware FFN panels."""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch

from .fertility_fusion_net import (
    ASFR_AGE_FEATURES,
    COHORT_INPUT_FIELDS,
    QUANTILES,
    QX_AGE_FEATURES,
    FertilityFusionNet,
    quantile_pinball_loss,
)

ORIGIN_COLUMNS = ["iso3", "loc_id", "origin_year", "feature_year"]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _fit_robust_scaler(values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Fit median/IQR scaling on the training partition only."""
    values = np.asarray(values, dtype=np.float64)
    with np.errstate(all="ignore"):
        median = np.nanmedian(values, axis=0)
        lower = np.nanquantile(values, 0.25, axis=0)
        upper = np.nanquantile(values, 0.75, axis=0)
    median = np.where(np.isfinite(median), median, 0.0)
    scale = upper - lower
    scale = np.where(np.isfinite(scale) & (scale > 1e-6), scale, 1.0)
    return median.astype(np.float32), scale.astype(np.float32)


def _interval_score(
    actual: np.ndarray,
    lower: np.ndarray,
    upper: np.ndarray,
    alpha: float,
) -> float:
    below = (2.0 / alpha) * (lower - actual) * (actual < lower)
    above = (2.0 / alpha) * (actual - upper) * (actual > upper)
    return float(np.mean(upper - lower + below + above))


def _conformal_interval_calibration(
    predictions: np.ndarray,
    targets: np.ndarray,
    validation_mask: np.ndarray,
) -> tuple[np.ndarray, list[dict[str, float | int]]]:
    """Widen prediction intervals using horizon-wise validation-only residual scores."""
    if predictions.ndim != 3 or predictions.shape[-1] != len(QUANTILES):
        raise ValueError("predictions must have shape [origins, horizons, 5]")
    if targets.shape != predictions.shape[:2] or validation_mask.shape != targets.shape:
        raise ValueError("targets and validation_mask must have shape [origins, horizons]")

    calibrated = predictions.copy()
    adjustments: list[dict[str, float | int]] = []
    for horizon_index in range(predictions.shape[1]):
        valid = validation_mask[:, horizon_index] & np.isfinite(targets[:, horizon_index])
        sample = targets[valid, horizon_index]
        if sample.size == 0:
            raise ValueError(
                f"no validation targets are available for horizon {horizon_index + 1}"
            )

        validation_quantiles = predictions[valid, horizon_index]
        scores80 = np.maximum.reduce([
            validation_quantiles[:, 1] - sample,
            sample - validation_quantiles[:, 3],
            np.zeros(sample.size, dtype=np.float32),
        ])
        scores95 = np.maximum.reduce([
            validation_quantiles[:, 0] - sample,
            sample - validation_quantiles[:, 4],
            np.zeros(sample.size, dtype=np.float32),
        ])

        def conformal_quantile(scores: np.ndarray, coverage: float) -> float:
            ordered = np.sort(scores)
            rank = min(len(ordered), int(np.ceil((len(ordered) + 1) * coverage)))
            return float(ordered[rank - 1])

        delta80 = conformal_quantile(scores80, 0.80)
        delta95 = conformal_quantile(scores95, 0.95)

        lower80 = predictions[:, horizon_index, 1] - delta80
        upper80 = predictions[:, horizon_index, 3] + delta80
        lower95 = np.minimum(
            predictions[:, horizon_index, 0] - delta95,
            lower80,
        )
        upper95 = np.maximum(
            predictions[:, horizon_index, 4] + delta95,
            upper80,
        )

        calibrated[:, horizon_index, 0] = np.maximum(lower95, 0.0)
        calibrated[:, horizon_index, 1] = np.maximum(lower80, 0.0)
        calibrated[:, horizon_index, 3] = np.maximum(upper80, 0.0)
        calibrated[:, horizon_index, 4] = np.maximum(upper95, 0.0)
        adjustments.append({
            "horizon": horizon_index + 1,
            "validation_n": int(sample.size),
            "delta_80": delta80,
            "delta_95": delta95,
        })

    if (
        np.any(calibrated[..., 0] > calibrated[..., 1])
        or np.any(calibrated[..., 1] > calibrated[..., 2])
        or np.any(calibrated[..., 2] > calibrated[..., 3])
        or np.any(calibrated[..., 3] > calibrated[..., 4])
    ):
        raise AssertionError("conformal calibration caused quantile crossing")
    return calibrated, adjustments


def _scale_values(
    values: np.ndarray,
    median: np.ndarray,
    scale: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    values = np.asarray(values, dtype=np.float32)
    missing = ~np.isfinite(values)
    imputed = np.where(missing, median, values)
    standardized = np.clip((imputed - median) / scale, -8.0, 8.0)
    return standardized.astype(np.float32), missing.astype(np.float32)


def _make_residual_targets(
    targets: np.ndarray,
    baseline_values: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Express labels as changes from the last TFR available at the cutoff."""
    baseline_for_model = np.nan_to_num(
        np.asarray(baseline_values, dtype=np.float32),
        nan=0.0,
    )
    return targets - baseline_for_model[:, None], baseline_for_model


def _build_origins(
    panel: pd.DataFrame,
    feature_names: list[str],
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Collapse horizon rows to one feature row per country/origin and target matrices."""
    required = set(ORIGIN_COLUMNS + ["horizon", "target_year", "target_tfr"])
    missing = required - set(panel.columns)
    if missing:
        raise ValueError(f"training panel lacks fields: {sorted(missing)}")
    if set(feature_names) - set(panel.columns):
        raise ValueError("training panel is missing feature columns listed in its manifest")

    ordered = panel.sort_values(ORIGIN_COLUMNS + ["horizon"]).reset_index(drop=True)
    origins = (
        ordered[ORIGIN_COLUMNS + ["geo_name"] + feature_names]
        .drop_duplicates(ORIGIN_COLUMNS, keep="first")
        .sort_values(ORIGIN_COLUMNS)
        .reset_index(drop=True)
    )
    keys = pd.MultiIndex.from_frame(origins[ORIGIN_COLUMNS])
    lookup = pd.Series(np.arange(len(origins), dtype=np.int64), index=keys)
    sample_keys = pd.MultiIndex.from_frame(ordered[ORIGIN_COLUMNS])
    sample_indices = lookup.reindex(sample_keys).to_numpy()
    if np.any(pd.isna(sample_indices)):
        raise ValueError("some panel rows did not map to a unique forecast origin")

    max_horizon = int(pd.to_numeric(ordered["horizon"], errors="raise").max())
    targets = np.full((len(origins), max_horizon), np.nan, dtype=np.float32)
    target_years = np.full((len(origins), max_horizon), -1, dtype=np.int16)
    horizons = pd.to_numeric(ordered["horizon"], errors="raise").to_numpy(dtype=int)
    target_values = pd.to_numeric(ordered["target_tfr"], errors="coerce").to_numpy(dtype=float)
    target_year_values = pd.to_numeric(ordered["target_year"], errors="raise").to_numpy(dtype=int)
    for row_index, origin_index in enumerate(sample_indices.astype(int)):
        horizon_index = horizons[row_index] - 1
        if not 0 <= horizon_index < max_horizon:
            raise ValueError("forecast horizon is outside the target matrix")
        if np.isfinite(targets[origin_index, horizon_index]):
            raise ValueError("duplicate country/origin/horizon label")
        targets[origin_index, horizon_index] = target_values[row_index]
        target_years[origin_index, horizon_index] = target_year_values[row_index]
    return origins, targets, target_years


def _make_splits(
    origins: pd.DataFrame,
    target_years: np.ndarray,
    targets: np.ndarray,
    *,
    train_target_end_year: int,
    validation_target_end_year: int,
    validation_origin_start_year: int,
    test_origin_start_year: int,
    heldout_country_fraction: float,
    seed: int,
) -> tuple[dict[str, np.ndarray], np.ndarray, list[str]]:
    if not 0.0 < heldout_country_fraction < 0.5:
        raise ValueError("heldout_country_fraction must be between 0 and 0.5")
    if not (
        train_target_end_year < validation_target_end_year
        and validation_origin_start_year >= train_target_end_year
        and test_origin_start_year >= validation_target_end_year
    ):
        raise ValueError("temporal split boundaries must be strictly increasing")

    countries = np.array(sorted(origins["iso3"].astype(str).unique()))
    rng = np.random.default_rng(seed)
    shuffled = countries.copy()
    rng.shuffle(shuffled)
    heldout_count = max(1, round(len(shuffled) * heldout_country_fraction))
    heldout_countries = sorted(shuffled[:heldout_count].tolist())
    heldout = origins["iso3"].astype(str).isin(heldout_countries).to_numpy()
    non_heldout = ~heldout

    origin_year = pd.to_numeric(origins["origin_year"], errors="raise").to_numpy(dtype=int)[:, None]
    valid_targets = np.isfinite(targets)
    target_year_valid = target_years >= 0

    train_mask = (
        valid_targets & target_year_valid
        & (target_years <= train_target_end_year)
        & non_heldout[:, None]
    )
    validation_mask = (
        valid_targets & target_year_valid
        & (origin_year >= validation_origin_start_year)
        & (target_years > train_target_end_year)
        & (target_years <= validation_target_end_year)
        & non_heldout[:, None]
    )
    temporal_test_mask = (
        valid_targets & target_year_valid
        & (origin_year >= test_origin_start_year)
        & (target_years > validation_target_end_year)
        & non_heldout[:, None]
    )
    country_test_mask = (
        valid_targets & target_year_valid
        & (origin_year >= test_origin_start_year)
        & (target_years > validation_target_end_year)
        & heldout[:, None]
    )
    masks = {
        "train": train_mask,
        "validation": validation_mask,
        "temporal_test": temporal_test_mask,
        "country_holdout_test": country_test_mask,
    }
    for name in ("train", "validation", "temporal_test", "country_holdout_test"):
        if not masks[name].any():
            raise ValueError(f"{name} split contains no observed target values")
    if (
        np.any(train_mask & validation_mask)
        or np.any(train_mask & temporal_test_mask)
        or np.any(train_mask & country_test_mask)
        or np.any(validation_mask & temporal_test_mask)
        or np.any(validation_mask & country_test_mask)
        or np.any(temporal_test_mask & country_test_mask)
    ):
        raise AssertionError("target cells overlap across training/validation/test partitions")
    if np.any(heldout[:, None] & (train_mask | validation_mask)):
        raise AssertionError("held-out countries entered training or validation")
    return masks, heldout, heldout_countries


def _make_age_profile(
    origins: pd.DataFrame,
    feature_names: list[str],
    train_indices: np.ndarray,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Create [age, ASFR/qx, availability] channels and fit age-wise scalers."""
    index = {name: position for position, name in enumerate(feature_names)}
    raw = origins[feature_names].to_numpy(dtype=np.float32)
    profile = np.zeros((len(origins), 101, 4), dtype=np.float32)
    scaler_manifest: dict[str, Any] = {}

    for channel, mask_channel, names in (
        (0, 2, ASFR_AGE_FEATURES),
        (1, 3, QX_AGE_FEATURES),
    ):
        available = [(name, index[name]) for name in names if name in index]
        if not available:
            raise ValueError(f"age profile features missing for channel {channel}")
        columns = np.array([position for _, position in available], dtype=int)
        values = raw[:, columns]
        median, scale = _fit_robust_scaler(values[train_indices])
        scaled, missing = _scale_values(values, median, scale)
        age_indices = np.array([int(name.rsplit("_", 1)[1]) for name, _ in available])
        profile[:, age_indices, channel] = scaled
        profile[:, age_indices, mask_channel] = 1.0 - missing
        scaler_manifest["asfr" if channel == 0 else "female_qx"] = {
            "features": [name for name, _ in available],
            "median": median.tolist(),
            "iqr_scale": scale.tolist(),
        }
    return profile, scaler_manifest


def _make_dense_branch(
    origins: pd.DataFrame,
    names: list[str],
    train_indices: np.ndarray,
) -> tuple[np.ndarray, dict[str, Any]]:
    raw = origins[names].to_numpy(dtype=np.float32)
    median, scale = _fit_robust_scaler(raw[train_indices])
    scaled, missing = _scale_values(raw, median, scale)
    branch = np.concatenate([scaled, missing], axis=1).astype(np.float32)
    scaler = {"features": names, "median": median.tolist(), "iqr_scale": scale.tolist()}
    return branch, scaler


def _make_cohort_tensor(
    origins: pd.DataFrame,
    sequence_path: Path,
    lookback_years: int,
    train_indices: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    sequence_columns = list(COHORT_INPUT_FIELDS)
    keys = ORIGIN_COLUMNS
    use_columns = list(dict.fromkeys(
        keys + ["birth_cohort", "source_year"] + sequence_columns
    ))
    sequences = pd.read_parquet(sequence_path, columns=use_columns)
    if sequences.empty:
        raise ValueError("cohort sequence file is empty")
    source_year = pd.to_numeric(sequences["source_year"], errors="raise").to_numpy(dtype=int)
    feature_year = pd.to_numeric(sequences["feature_year"], errors="raise").to_numpy(dtype=int)
    birth_cohort = pd.to_numeric(sequences["birth_cohort"], errors="raise").to_numpy(dtype=int)
    age_at_feature = pd.to_numeric(
        sequences["age_at_feature_year"], errors="raise"
    ).to_numpy(dtype=int)
    age_at_source = pd.to_numeric(
        sequences["age_at_source_year"], errors="raise"
    ).to_numpy(dtype=int)
    years_before_input = pd.to_numeric(
        sequences["years_before_feature_year"], errors="raise"
    ).to_numpy(dtype=int)
    if np.any(source_year > feature_year):
        raise ValueError("cohort sequence contains a source year after the feature cutoff")
    if not np.array_equal(feature_year - source_year, years_before_input):
        raise ValueError("cohort sequence years_before_feature_year does not match its years")
    if not np.array_equal(feature_year - birth_cohort, age_at_feature):
        raise ValueError("cohort sequence age_at_feature_year is inconsistent with its cohort")
    if not np.array_equal(source_year - birth_cohort, age_at_source):
        raise ValueError("cohort sequence age_at_source_year is inconsistent with its cohort")
    if sequences.duplicated(keys + ["birth_cohort", "source_year"]).any():
        raise ValueError("cohort sequence contains duplicate country/origin/cohort/year rows")

    origin_keys = pd.MultiIndex.from_frame(origins[keys])
    origin_lookup = pd.Series(np.arange(len(origins), dtype=np.int64), index=origin_keys)
    sequence_keys = pd.MultiIndex.from_frame(sequences[keys])
    origin_indices = origin_lookup.reindex(sequence_keys).to_numpy()
    if np.any(pd.isna(origin_indices)):
        raise ValueError("cohort rows do not map to a static country/origin example")
    cohort_indices = (
        pd.to_numeric(sequences["age_at_feature_year"], errors="raise").to_numpy(dtype=int) - 15
    )
    years_before = pd.to_numeric(
        sequences["years_before_feature_year"], errors="raise"
    ).to_numpy(dtype=int)
    step_indices = lookback_years - years_before
    if np.any((cohort_indices < 0) | (cohort_indices >= 35)):
        raise ValueError("cohort age is outside the modeled 15-49 range")
    if np.any((step_indices < 0) | (step_indices > lookback_years)):
        raise ValueError("cohort source year is outside the configured lookback")

    n_origins = len(origins)
    n_steps = lookback_years + 1
    values = np.full(
        (n_origins, 35, n_steps, len(sequence_columns)),
        np.nan,
        dtype=np.float32,
    )
    present = np.zeros((n_origins, 35, n_steps), dtype=bool)
    ids = origin_indices.astype(int)
    row_values = sequences[sequence_columns].to_numpy(dtype=np.float32)
    values[ids, cohort_indices, step_indices, :] = row_values
    present[ids, cohort_indices, step_indices] = True

    fit_rows = values[train_indices][present[train_indices]]
    if fit_rows.size == 0:
        raise ValueError("no cohort rows are available for fitting sequence scalers")
    median, scale = _fit_robust_scaler(fit_rows)
    missing = ~np.isfinite(values)
    imputed = np.where(missing, median, values)
    standardized = np.clip((imputed - median) / scale, -8.0, 8.0).astype(np.float32)
    standardized[~present] = 0.0
    missing = missing.astype(np.float32)
    missing[~present] = 1.0
    row_mask = present.astype(np.float32)[..., None]
    model_input = np.concatenate([standardized, missing, row_mask], axis=-1).astype(np.float32)
    cohort_mask = present.any(axis=2)
    scaler = {
        "features": sequence_columns,
        "median": median.tolist(),
        "iqr_scale": scale.tolist(),
        "lookback_years": lookback_years,
    }
    return model_input, cohort_mask, scaler


def _country_balancing_weights(mask: np.ndarray, origins: pd.DataFrame) -> np.ndarray:
    counts = mask.sum(axis=1)
    country_counts: dict[str, int] = {}
    for country, count in zip(origins["iso3"].astype(str), counts):
        country_counts[country] = country_counts.get(country, 0) + int(count)
    weights = np.zeros(mask.shape, dtype=np.float32)
    for index, country in enumerate(origins["iso3"].astype(str)):
        if counts[index]:
            weights[index, :] = mask[index].astype(np.float32) / max(country_counts[country], 1)
    valid = weights[mask]
    if valid.size:
        weights *= float(valid.size) / float(weights.sum())
    return weights


def _to_torch(array: np.ndarray, device: torch.device) -> torch.Tensor:
    return torch.as_tensor(np.asarray(array), dtype=torch.float32, device=device)


def _forward(
    model: FertilityFusionNet,
    arrays: dict[str, np.ndarray],
    indices: np.ndarray,
    device: torch.device,
) -> torch.Tensor:
    import torch

    return model(
        _to_torch(arrays["profile"][indices], device),
        _to_torch(arrays["pyramid"][indices], device),
        _to_torch(arrays["context"][indices], device),
        _to_torch(arrays["cohorts"][indices], device),
        torch.as_tensor(arrays["cohort_mask"][indices], dtype=torch.bool, device=device),
    )


def _masked_loss(
    model: FertilityFusionNet,
    arrays: dict[str, np.ndarray],
    indices: np.ndarray,
    target_mask: np.ndarray,
    target_weights: np.ndarray,
    device: torch.device,
    batch_size: int,
) -> float:
    model.eval()
    weighted_loss = 0.0
    denominator = 0.0
    with torch.no_grad():
        for start in range(0, len(indices), batch_size):
            batch_indices = indices[start:start + batch_size]
            prediction = _forward(model, arrays, batch_indices, device)
            target = _to_torch(
                np.nan_to_num(arrays["targets"][batch_indices], nan=0.0), device
            )
            mask = torch.as_tensor(target_mask[batch_indices], dtype=torch.bool, device=device)
            weights = _to_torch(target_weights[batch_indices], device)
            effective = (mask.to(dtype=torch.float32) * weights).sum().item()
            if effective == 0:
                continue
            loss = quantile_pinball_loss(prediction, target, mask, weights)
            weighted_loss += float(loss.item()) * effective
            denominator += effective
    if denominator == 0:
        raise ValueError("evaluation split contains no weighted target values")
    return weighted_loss / denominator


def _score_rows(
    origins: pd.DataFrame,
    target_values: np.ndarray,
    target_years: np.ndarray,
    target_mask: np.ndarray,
    predictions: np.ndarray,
    baseline_values: np.ndarray,
    split_name: str,
    model_name: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows = []
    n_origins = target_values.shape[0]
    for origin_index in range(n_origins):
        if not target_mask[origin_index].any():
            continue
        origin = origins.iloc[origin_index]
        for horizon_index in np.flatnonzero(target_mask[origin_index]):
            quantiles = predictions[origin_index, horizon_index]
            rows.append({
                "split": split_name,
                "model": model_name,
                "iso3": origin["iso3"],
                "loc_id": int(origin["loc_id"]) if pd.notna(origin["loc_id"]) else -1,
                "origin": int(origin["origin_year"]),
                "year": int(target_years[origin_index, horizon_index]),
                "horizon": int(horizon_index + 1),
                "actual_tfr": float(target_values[origin_index, horizon_index]),
                "last_observed_tfr": float(baseline_values[origin_index]),
                "q025": float(quantiles[0]),
                "q10": float(quantiles[1]),
                "median": float(quantiles[2]),
                "q90": float(quantiles[3]),
                "q975": float(quantiles[4]),
            })
    forecasts = pd.DataFrame(rows)
    if forecasts.empty:
        raise ValueError(f"{split_name} produced no forecast rows")
    score_rows = []
    for horizon, group in forecasts.groupby("horizon"):
        actual = group["actual_tfr"].to_numpy(dtype=float)
        last = group["last_observed_tfr"].to_numpy(dtype=float)
        baseline_valid = np.isfinite(last)
        median = group["median"].to_numpy(dtype=float)
        q10 = group["q10"].to_numpy(dtype=float)
        q90 = group["q90"].to_numpy(dtype=float)
        q025 = group["q025"].to_numpy(dtype=float)
        q975 = group["q975"].to_numpy(dtype=float)
        denominator = np.abs(actual) + np.abs(median)
        smape_values = np.divide(
            2.0 * np.abs(actual - median),
            denominator,
            out=np.zeros_like(actual),
            where=denominator > 0,
        )
        country_mae = group.assign(abs_error=np.abs(actual - median)).groupby("iso3")["abs_error"].mean()
        baseline_error = np.abs(actual[baseline_valid] - last[baseline_valid])
        model_error_on_baseline = np.abs(actual[baseline_valid] - median[baseline_valid])
        score_rows.append({
            "split": split_name,
            "horizon": int(horizon),
            "n": len(group),
            "n_countries": int(group["iso3"].nunique()),
            "MAE": float(np.mean(np.abs(actual - median))),
            "country_macro_MAE": float(country_mae.mean()),
            "RMSE": float(np.sqrt(np.mean(np.square(actual - median)))),
            "sMAPE_pct": float(100.0 * np.mean(smape_values)),
            "model_MAE_on_baseline_subset": (
                float(model_error_on_baseline.mean()) if baseline_valid.any() else np.nan
            ),
            "model_RMSE_on_baseline_subset": (
                float(np.sqrt(np.mean(np.square(model_error_on_baseline))))
                if baseline_valid.any() else np.nan
            ),
            "baseline_last_tfr_MAE": float(np.mean(baseline_error)) if baseline_valid.any() else np.nan,
            "baseline_last_tfr_RMSE": float(np.sqrt(np.mean(np.square(baseline_error)))) if baseline_valid.any() else np.nan,
            "baseline_last_tfr_n": int(baseline_valid.sum()),
            "coverage_80": float(np.mean((actual >= q10) & (actual <= q90))),
            "coverage_95": float(np.mean((actual >= q025) & (actual <= q975))),
            "interval_score_80": _interval_score(actual, q10, q90, 0.20),
            "interval_score_95": _interval_score(actual, q025, q975, 0.05),
            "pinball_025": float(np.mean(np.maximum(0.025 * (actual - q025), -0.975 * (actual - q025)))),
            "pinball_10": float(np.mean(np.maximum(0.10 * (actual - q10), -0.90 * (actual - q10)))),
            "pinball_50": float(np.mean(np.maximum(0.50 * (actual - median), -0.50 * (actual - median)))),
            "pinball_90": float(np.mean(np.maximum(0.90 * (actual - q90), -0.10 * (actual - q90)))),
            "pinball_975": float(np.mean(np.maximum(0.975 * (actual - q975), -0.025 * (actual - q975)))),
        })
    return forecasts, pd.DataFrame(score_rows)


def train_fertility_fusion_net(
    panel_path: Path,
    cohort_path: Path,
    panel_manifest_path: Path,
    output_dir: Path,
    *,
    seed: int = 1234,
    train_target_end_year: int = 1990,
    validation_target_end_year: int = 2005,
    validation_origin_start_year: int = 1990,
    test_origin_start_year: int = 2005,
    heldout_country_fraction: float = 0.20,
    epochs: int = 30,
    batch_size: int = 128,
    learning_rate: float = 1e-3,
    weight_decay: float = 1e-4,
    patience: int = 6,
    dropout: float = 0.15,
    use_cohort: bool = True,
) -> dict:
    """Train FFN with target-year temporal cutoffs and a country-held-out test."""
    if epochs <= 0 or batch_size <= 0 or patience <= 0:
        raise ValueError("epochs, batch_size and patience must be positive")
    if learning_rate <= 0 or weight_decay < 0:
        raise ValueError("learning_rate must be positive and weight_decay non-negative")
    if not (
        train_target_end_year < validation_target_end_year
        and validation_origin_start_year >= train_target_end_year
        and test_origin_start_year >= validation_target_end_year
    ):
        raise ValueError("training, validation and test time boundaries are not ordered")

    panel_path, cohort_path, panel_manifest_path = (
        Path(panel_path), Path(cohort_path), Path(panel_manifest_path)
    )
    output_dir = Path(output_dir)
    panel_manifest = json.loads(panel_manifest_path.read_text(encoding="utf-8"))
    if not all(panel_manifest.get("validation", {}).values()):
        raise ValueError("training panel manifest contains failed leakage validations")
    if panel_manifest.get("projection_rows_used") != 0:
        raise ValueError("training panel manifest reports WPP projection rows in predictors")
    feature_names = list(panel_manifest["numeric_feature_columns"])
    lookback_years = int(panel_manifest["cohort_lookback_years"])
    panel = pd.read_parquet(panel_path)
    origins, targets, target_years = _build_origins(panel, feature_names)
    baseline_values = pd.to_numeric(
        origins.get("empirical_tfr_latest_asof", pd.Series(np.nan, index=origins.index)),
        errors="coerce",
    ).to_numpy(dtype=np.float32)
    residual_targets, baseline_for_model = _make_residual_targets(
        targets, baseline_values
    )
    split_masks, _, heldout_countries = _make_splits(
        origins, target_years, targets,
        train_target_end_year=train_target_end_year,
        validation_target_end_year=validation_target_end_year,
        validation_origin_start_year=validation_origin_start_year,
        test_origin_start_year=test_origin_start_year,
        heldout_country_fraction=heldout_country_fraction,
        seed=seed,
    )
    train_indices = np.flatnonzero(split_masks["train"].any(axis=1))
    validation_indices = np.flatnonzero(split_masks["validation"].any(axis=1))
    temporal_test_indices = np.flatnonzero(split_masks["temporal_test"].any(axis=1))
    country_test_indices = np.flatnonzero(split_masks["country_holdout_test"].any(axis=1))
    if min(map(len, (train_indices, validation_indices, temporal_test_indices, country_test_indices))) == 0:
        raise ValueError("one or more model splits contain no origins")

    profile_values, profile_scaler = _make_age_profile(
        origins, feature_names, train_indices
    )
    groups = {
        "pyramid": [name for name in feature_names if name.startswith("wpp_pyramid_")],
        "context": [
            name for name in feature_names
            if not name.startswith("wpp_pyramid_")
            and not name.startswith("wpp_asfr_age_")
            and not name.startswith("wpp_female_qx_age_")
        ],
    }
    if not groups["pyramid"] or not groups["context"]:
        raise ValueError("pyramid and context feature groups must be non-empty")
    pyramid_values, pyramid_scaler = _make_dense_branch(
        origins, groups["pyramid"], train_indices
    )
    context_values, context_scaler = _make_dense_branch(
        origins, groups["context"], train_indices
    )
    if use_cohort:
        cohort_values, cohort_mask, cohort_scaler = _make_cohort_tensor(
            origins, cohort_path, lookback_years, train_indices
        )
    else:
        cohort_values = np.zeros((len(origins), 1, 1, 2 * len(COHORT_INPUT_FIELDS) + 1), dtype=np.float32)
        cohort_mask = np.zeros((len(origins), 1), dtype=bool)
        cohort_scaler = {"enabled": False}

    arrays = {
        "profile": profile_values,
        "pyramid": pyramid_values,
        "context": context_values,
        "cohorts": cohort_values,
        "cohort_mask": cohort_mask,
        "targets": residual_targets,
    }

    train_weights = _country_balancing_weights(split_masks["train"], origins)
    validation_weights = _country_balancing_weights(split_masks["validation"], origins)
    torch.manual_seed(seed)
    random.seed(seed)
    np.random.seed(seed)
    torch.set_num_threads(min(4, max(1, torch.get_num_threads())))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = FertilityFusionNet(
        pyramid_input_dim=pyramid_values.shape[1],
        context_input_dim=context_values.shape[1],
        horizon_count=targets.shape[1],
        cohort_input_dim=cohort_values.shape[-1],
        dropout=dropout,
        use_cohort=use_cohort,
    ).to(device)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=learning_rate, weight_decay=weight_decay
    )
    best_validation = float("inf")
    best_state = None
    epochs_without_improvement = 0
    history = []
    rng = np.random.default_rng(seed)

    for epoch in range(1, epochs + 1):
        model.train()
        order = rng.permutation(train_indices)
        losses = []
        for start in range(0, len(order), batch_size):
            batch_indices = order[start:start + batch_size]
            prediction = _forward(model, arrays, batch_indices, device)
            target = _to_torch(
                np.nan_to_num(residual_targets[batch_indices], nan=0.0), device
            )
            mask = torch.as_tensor(
                split_masks["train"][batch_indices], dtype=torch.bool, device=device
            )
            weights = _to_torch(train_weights[batch_indices], device)
            loss = quantile_pinball_loss(prediction, target, mask, weights)
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            losses.append(float(loss.item()))

        validation_loss = _masked_loss(
            model, arrays, validation_indices,
            split_masks["validation"], validation_weights,
            device, batch_size,
        )
        training_loss = float(np.mean(losses))
        history.append({
            "epoch": epoch,
            "training_pinball": training_loss,
            "validation_pinball": validation_loss,
            "learning_rate": float(optimizer.param_groups[0]["lr"]),
        })
        if validation_loss < best_validation - 1e-6:
            best_validation = validation_loss
            best_state = {
                name: value.detach().cpu().clone()
                for name, value in model.state_dict().items()
            }
            epochs_without_improvement = 0
        else:
            epochs_without_improvement += 1
            if epochs_without_improvement >= patience:
                break

    if best_state is None:
        raise RuntimeError("training did not produce a valid model checkpoint")
    model.load_state_dict(best_state)
    model.eval()

    predictions = np.full((len(origins), targets.shape[1], len(QUANTILES)), np.nan, dtype=np.float32)
    all_indices = np.arange(len(origins))
    with torch.no_grad():
        for start in range(0, len(all_indices), batch_size):
            batch_indices = all_indices[start:start + batch_size]
            predictions[batch_indices] = _forward(
                model, arrays, batch_indices, device
            ).cpu().numpy()

    predictions = np.maximum(
        predictions + baseline_for_model[:, None, None],
        0.0,
    )
    predictions, interval_calibration = _conformal_interval_calibration(
        predictions, targets, split_masks["validation"]
    )
    model_name = "FertilityFusionNet" if use_cohort else "FertilityFusionNet_static_only"
    temporal_forecasts, temporal_scores = _score_rows(
        origins, targets, target_years, split_masks["temporal_test"],
        predictions, baseline_values, "temporal_test", model_name,
    )
    country_forecasts, country_scores = _score_rows(
        origins, targets, target_years, split_masks["country_holdout_test"],
        predictions, baseline_values, "country_holdout_test", model_name,
    )
    forecasts = pd.concat([temporal_forecasts, country_forecasts], ignore_index=True)
    scores = pd.concat([temporal_scores, country_scores], ignore_index=True)

    output_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = output_dir / "fertility_fusion_net.pt"
    history_path = output_dir / "ffn_training_history.csv"
    forecast_path = output_dir / "ffn_test_forecasts.csv"
    scores_path = output_dir / "ffn_test_metrics_by_horizon.csv"
    model_manifest_path = output_dir / "ffn_model_manifest.json"
    torch.save({
        "state_dict": best_state,
        "feature_names": feature_names,
        "feature_groups": groups,
        "profile_scaler": profile_scaler,
        "pyramid_scaler": pyramid_scaler,
        "context_scaler": context_scaler,
        "cohort_scaler": cohort_scaler,
        "model_config": {
            "pyramid_input_dim": int(pyramid_values.shape[1]),
            "context_input_dim": int(context_values.shape[1]),
            "cohort_input_dim": int(cohort_values.shape[-1]),
            "horizon_count": int(targets.shape[1]),
            "dropout": dropout,
            "use_cohort": use_cohort,
        },
        "quantiles": list(QUANTILES),
        "target_transform": "future_tfr_minus_latest_observed_tfr_at_feature_cutoff",
        "forecast_reconstruction": "max(0, latest_observed_tfr + predicted_residual_quantiles)",
        "interval_calibration": {
            "method": "horizonwise_split_conformal",
            "fit_split": "validation",
            "adjustments": interval_calibration,
        },
    }, checkpoint_path)
    pd.DataFrame(history).to_csv(history_path, index=False)
    forecasts.to_csv(forecast_path, index=False)
    scores.to_csv(scores_path, index=False)

    split_target_year_ranges = {
        name: {
            "min": int(target_years[mask].min()),
            "max": int(target_years[mask].max()),
        }
        for name, mask in split_masks.items()
    }
    split_origin_year_ranges = {
        name: {
            "min": int(origins.loc[mask.any(axis=1), "origin_year"].min()),
            "max": int(origins.loc[mask.any(axis=1), "origin_year"].max()),
        }
        for name, mask in split_masks.items()
    }
    manifest = {
        "schema_version": "1.0.0",
        "model_name": model_name,
        "model_type": (
            "multi_stream_gru_attention_residual_quantile_forecaster"
            if use_cohort else "age_profile_pyramid_context_residual_quantile_ablation"
        ),
        "target_transform": "future_tfr_minus_latest_observed_tfr_at_feature_cutoff",
        "forecast_reconstruction": "max(0, latest_observed_tfr + predicted_residual_quantiles)",
        "interval_calibration": {
            "method": "horizonwise_split_conformal",
            "fit_split": "validation",
            "coverage_targets": {"80": 0.80, "95": 0.95},
            "adjustments": interval_calibration,
            "test_labels_used_for_calibration": False,
        },
        "use_cohort_encoder": use_cohort,
        "created_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "seed": seed,
        "device": str(device),
        "panel_path": str(panel_path),
        "cohort_sequence_path": str(cohort_path),
        "panel_manifest_path": str(panel_manifest_path),
        "panel_sha256": _sha256(panel_path),
        "cohort_sequence_sha256": _sha256(cohort_path) if use_cohort else None,
        "training_target_end_year": train_target_end_year,
        "validation_target_end_year": validation_target_end_year,
        "validation_origin_start_year": validation_origin_start_year,
        "test_origin_start_year": test_origin_start_year,
        "heldout_country_fraction": heldout_country_fraction,
        "heldout_countries": heldout_countries,
        "training_origins": len(train_indices),
        "validation_origins": len(validation_indices),
        "temporal_test_origins": len(temporal_test_indices),
        "country_holdout_test_origins": len(country_test_indices),
        "training_target_cells": int(split_masks["train"].sum()),
        "validation_target_cells": int(split_masks["validation"].sum()),
        "temporal_test_target_cells": int(split_masks["temporal_test"].sum()),
        "country_holdout_test_target_cells": int(split_masks["country_holdout_test"].sum()),
        "split_target_year_ranges": split_target_year_ranges,
        "split_origin_year_ranges": split_origin_year_ranges,
        "epochs_requested": epochs,
        "epochs_completed": len(history),
        "best_validation_pinball": best_validation,
        "batch_size": batch_size,
        "learning_rate": learning_rate,
        "weight_decay": weight_decay,
        "patience": patience,
        "dropout": dropout,
        "profile_features": int(sum(
            name.startswith(("wpp_asfr_age_", "wpp_female_qx_age_"))
            for name in feature_names
        )),
        "asfr_age_features": int(sum(name.startswith("wpp_asfr_age_") for name in feature_names)),
        "qx_age_features": int(sum(name.startswith("wpp_female_qx_age_") for name in feature_names)),
        "pyramid_features": len(groups["pyramid"]),
        "context_features": len(groups["context"]),
        "cohort_sequence_input_fields": list(COHORT_INPUT_FIELDS),
        "quantiles": list(QUANTILES),
        "forecasts": str(forecast_path),
        "metrics": str(scores_path),
        "checkpoint": str(checkpoint_path),
        "validation_protocol": (
            "Training labels target_year<=1990; validation uses forecast origins>=1990 "
            "and target_year 1991-2005; temporal test uses forecast origins>=2005 and "
            "target_year>=2006. Since all horizons are positive, validation origins end "
            "in 2004 and do not overlap temporal-test origins. Validation supplies at least "
            "one calibration example for each 1-15 year horizon. Twenty percent of ISO3 "
            "countries are excluded from all training/validation and reported as a "
            "separate country-held-out test."
        ),
        "metrics_summary": {
            split: scores.loc[scores["split"] == split].to_dict(orient="records")
            for split in scores["split"].unique()
        },
        "model_weights_sha256": _sha256(checkpoint_path),
    }
    model_manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    return manifest
