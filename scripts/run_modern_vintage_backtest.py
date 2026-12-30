#!/usr/bin/env python3
"""Compare five fertility forecasting methods on recent observed TFR outcomes."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import urllib.request
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fertility_lab.forecast_stack import (
    STACK_MODEL,
    blend_forecasts,
    fit_horizon_weights,
    historical_country_bootstrap,
    historical_country_holdout_validation,
    historical_forecast_wide,
    historical_rolling_validation,
)
from import_ihme_gbd import import_gbd
from import_pooled_spline import import_predictions as import_spline_predictions

ORIGIN = 2023
WPP_REPOSITORY = "PPgp/wpp2024"
WPP_COMMIT = "2da7768ae64fc74105d3f9e98f9a74d37b62f99a"
FILES = {
    "central": "tfrprojMed.txt",
    "q10": "tfrproj80l.txt",
    "q90": "tfrproj80u.txt",
    "q025": "tfrproj95l.txt",
    "q975": "tfrproj95u.txt",
}
NEURAL = {
    "y_hat_025": "q025", "y_hat_100": "q10", "y_hat_500": "central",
    "y_hat_900": "q90", "y_hat_975": "q975",
}
QCOLS = ["q025", "q10", "central", "q90", "q975"]
MODELS = ["ABM", "NeuralTFR", "PooledSplineQR", "BayesTFR", "IHME GBD 2021"]


def get_wpp_files(cache: Path, repository: str = WPP_REPOSITORY,
                  commit: str = WPP_COMMIT) -> tuple[dict[str, Path], dict[str, str]]:
    cache.mkdir(parents=True, exist_ok=True)
    paths, hashes = {}, {}
    for key, name in FILES.items():
        path = cache / name
        if not path.exists():
            url = f"https://raw.githubusercontent.com/{repository}/{commit}/data-raw/{name}"
            request = urllib.request.Request(url, headers={"User-Agent": "FertilityForecastLab/1.0"})
            with urllib.request.urlopen(request, timeout=90) as response:
                path.write_bytes(response.read())
        paths[key] = path
        hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return paths, hashes


def read_wide(path: Path, value: str, years: tuple[int, ...]) -> pd.DataFrame:
    wide = pd.read_csv(path, sep="\t", low_memory=False)
    wide.columns = wide.columns.map(str)
    columns = [str(year) for year in years]
    missing = set(columns) - set(wide.columns)
    if missing:
        raise ValueError(f"{path.name}: missing years {sorted(missing)}")
    long = wide.melt(id_vars="country_code", value_vars=columns,
                     var_name="year", value_name=value)
    long["loc_id"] = pd.to_numeric(long.pop("country_code"), errors="coerce")
    long["year"] = long["year"].astype(int)
    long[value] = pd.to_numeric(long[value], errors="coerce")
    return long.dropna(subset=["loc_id", value]).astype({"loc_id": int})


def import_bayes(paths: dict[str, Path], mapping: pd.DataFrame, years: tuple[int, ...],
                 origin: int, release: str) -> pd.DataFrame:
    frames = [read_wide(paths[key], key, years) for key in FILES]
    result = frames[0]
    for frame in frames[1:]:
        result = result.merge(frame, on=["loc_id", "year"], validate="one_to_one")
    result = result.merge(mapping, on="loc_id", how="inner", validate="many_to_one")
    ordered = ((result.q025 <= result.q10) & (result.q10 <= result["central"]) &
               (result["central"] <= result.q90) & (result.q90 <= result.q975))
    if result.empty or not ordered.all():
        raise ValueError(f"Invalid or empty {release} BayesTFR forecast table")
    result["origin"], result["model"], result["release"] = origin, "BayesTFR", release
    return result[["model", "release", "iso3", "loc_id", "origin", "year", *QCOLS]]


def import_neural(path: Path, mapping: pd.DataFrame, origin: int) -> pd.DataFrame:
    frame = pd.read_parquet(path)
    required = {"id", "period", "year", "row_set", *NEURAL}
    if required - set(frame.columns):
        raise ValueError(f"NeuralTFR columns missing: {sorted(required - set(frame.columns))}")
    # Do not apply in_balanced: that flag requires the full 15-year target path.
    frame = frame.loc[(frame.period == origin) & (frame.row_set == "test")].copy()
    if frame.empty:
        raise ValueError(f"No NeuralTFR test forecasts for origin={origin}")
    frame["loc_id"] = pd.to_numeric(frame["id"], errors="raise").astype(int)
    frame["year"] = pd.to_numeric(frame["year"], errors="raise").astype(int)
    frame = frame.merge(mapping, on="loc_id", how="inner", validate="many_to_one")
    frame = frame.groupby(["iso3", "loc_id", "year"], as_index=False)[list(NEURAL)].median()
    frame = frame.rename(columns=NEURAL)
    frame["origin"], frame["model"] = origin, "NeuralTFR"
    frame["release"] = f"NeuralTFR origin={origin}; 10-seed ensemble"
    ordered = ((frame.q025 <= frame.q10) & (frame.q10 <= frame["central"]) &
               (frame["central"] <= frame.q90) & (frame.q90 <= frame.q975))
    if not ordered.all():
        raise ValueError("NeuralTFR quantiles are not ordered")
    return frame[["model", "release", "iso3", "loc_id", "origin", "year", *QCOLS]]


def import_spline(path: Path, wpp_panel_file: Path, origin: int) -> pd.DataFrame:
    """Import the authors' direct pooled spline QR forecast without full-horizon filtering."""
    with tempfile.TemporaryDirectory(prefix="fertility-spline-") as directory:
        frame = import_spline_predictions(
            path,
            wpp_panel_file,
            Path(directory) / "spline.csv",
            include_unbalanced=True,
        )
    frame = frame.loc[frame["origin"].eq(origin)].copy()
    if frame.empty:
        raise ValueError(f"No PooledSplineQR forecasts for origin={origin}")
    frame = frame.rename(columns={"median": "central"})
    frame["release"] = f"PooledSplineQR origin={origin}; recorded upstream forecast"
    ordered = (
        (frame.q025 <= frame.q10)
        & (frame.q10 <= frame["central"])
        & (frame["central"] <= frame.q90)
        & (frame.q90 <= frame.q975)
    )
    if not ordered.all():
        raise ValueError("PooledSplineQR quantiles are not ordered")
    return frame[["model", "release", "iso3", "loc_id", "origin", "year", *QCOLS]]


def import_ihme(path: Path, wpp_panel_file: Path) -> pd.DataFrame:
    """Import IHME rows only into memory; the source-country forecast table is never exported."""
    with tempfile.TemporaryDirectory(prefix="fertility-ihme-") as directory:
        frame = import_gbd(
            path,
            wpp_panel_file,
            Path(directory) / "ihme_ephemeral.csv",
            min_mapped_locations=204,
        )
    frame = frame.rename(columns={"median": "central"})
    frame["release"] = "IHME GBD 2021 Reference; origin=2021; val central with 95% bounds"
    frame["model"] = "IHME GBD 2021"
    if frame["q10"].notna().any() or frame["q90"].notna().any():
        raise ValueError("IHME GBD 2021 provides 95% bounds only")
    return frame[["model", "release", "iso3", "loc_id", "origin", "year", *QCOLS]]


def import_abm(path: Path, origin: int) -> pd.DataFrame:
    frame = pd.read_csv(path)
    required = {"iso3", "loc_id", "origin", "year", "q025", "q10", "median", "q90", "q975", "tfr_calibration_source"}
    if required - set(frame.columns):
        raise ValueError(f"ABM columns missing: {sorted(required - set(frame.columns))}")
    frame = frame.loc[frame.origin == origin].copy().rename(columns={"median": "central"})
    if frame.empty:
        raise ValueError(f"No ABM forecasts for origin={origin}")
    frame["abm_calibration_source"] = frame["tfr_calibration_source"].astype("string").str.strip()
    allowed_sources = {"empirical_tfr", "wpp_asfr_fallback"}
    sources = set(frame["abm_calibration_source"].dropna().unique())
    if not sources or not sources <= allowed_sources or frame["abm_calibration_source"].isna().any():
        raise ValueError(f"Unknown or missing ABM calibration source: {sorted(sources)}")
    if frame.duplicated(["iso3", "loc_id", "origin", "year"]).any():
        raise ValueError("Duplicate ABM country-year forecast rows")
    frame["model"] = "ABM"
    frame["release"] = f"ABM v0.2; history clipped at origin={origin}"
    return frame[["model", "release", "abm_calibration_source", "iso3", "loc_id", "origin", "year", *QCOLS]]


def metrics(frame: pd.DataFrame) -> dict:
    actual = frame["tfr"].to_numpy(float)
    central = frame["central"].to_numpy(float)
    error = central - actual
    denominator = np.abs(central) + np.abs(actual)
    smape = np.divide(200 * np.abs(error), denominator,
                      out=np.zeros_like(error), where=denominator != 0)

    def pinball(column: str, tau: float) -> float:
        prediction = frame[column].to_numpy(float)
        if np.isnan(prediction).all():
            return float("nan")
        if not np.isfinite(prediction).all():
            raise ValueError(f"{column} is only partially available in {frame.model.iloc[0]}")
        residual = actual - prediction
        return float(np.maximum(tau * residual, (tau - 1) * residual).mean())

    def winkler(lower_column: str, upper_column: str, alpha: float) -> float:
        lower = frame[lower_column].to_numpy(float)
        upper = frame[upper_column].to_numpy(float)
        if np.isnan(lower).all() and np.isnan(upper).all():
            return float("nan")
        if not np.isfinite(lower).all() or not np.isfinite(upper).all():
            raise ValueError(f"{lower_column}/{upper_column} bounds are partially missing")
        return float((
            upper - lower
            + (2 / alpha) * np.maximum(lower - actual, 0)
            + (2 / alpha) * np.maximum(actual - upper, 0)
        ).mean())

    lower80, upper80 = frame["q10"].to_numpy(float), frame["q90"].to_numpy(float)
    if np.isnan(lower80).all() and np.isnan(upper80).all():
        coverage80 = float("nan")
    elif not np.isfinite(lower80).all() or not np.isfinite(upper80).all():
        raise ValueError("80% interval bounds are only partially available")
    else:
        coverage80 = 100 * np.mean((actual >= lower80) & (actual <= upper80))

    def empirical_fraction_below(column: str) -> float:
        prediction = frame[column].to_numpy(float)
        if np.isnan(prediction).all():
            return float("nan")
        if not np.isfinite(prediction).all():
            raise ValueError(f"{column} is only partially available in {frame.model.iloc[0]}")
        return float(np.mean(actual <= prediction))

    model_name = str(frame["model"].iloc[0])
    has_median_quantile = model_name in {"ABM", "NeuralTFR", "PooledSplineQR", STACK_MODEL}

    return {
        "n_cells": len(frame),
        "n_countries": frame.iso3.nunique(),
        "MAE": np.abs(error).mean(),
        "RMSE": np.sqrt(np.mean(error ** 2)),
        "sMAPE_pct": smape.mean(),
        "bias": error.mean(),
        "pinball025": pinball("q025", .025),
        "pinball10": pinball("q10", .10),
        "pinball50": pinball("central", .50) if has_median_quantile else float("nan"),
        "pinball90": pinball("q90", .90),
        "pinball975": pinball("q975", .975),
        "coverage80_pct": coverage80,
        "coverage95_pct": 100 * np.mean((actual >= frame.q025) & (actual <= frame.q975)),
        "winkler80": winkler("q10", "q90", .20),
        "winkler95": winkler("q025", "q975", .05),
        "calibration025": empirical_fraction_below("q025"),
        "calibration10": empirical_fraction_below("q10"),
        "calibration50": empirical_fraction_below("central") if has_median_quantile else float("nan"),
        "calibration90": empirical_fraction_below("q90"),
        "calibration975": empirical_fraction_below("q975"),
    }

def score_window(predictions: pd.DataFrame, observed: pd.DataFrame, weights: pd.DataFrame,
                 years: list[int], name: str) -> tuple[pd.DataFrame, pd.DataFrame, dict, pd.DataFrame]:
    observed_keys = set(map(tuple, observed.loc[
        observed.year.isin(years), ["iso3", "year"]
    ].drop_duplicates().itertuples(index=False, name=None)))
    part = predictions.loc[predictions.year.isin(years)].merge(
        observed, on=["iso3", "year"], how="inner", validate="many_to_one")
    present = set(part.model.dropna().unique())
    active_models = [model for model in MODELS if model in present]
    if STACK_MODEL in present:
        active_models.append(STACK_MODEL)
    if set(MODELS) - set(active_models):
        raise ValueError(f"missing benchmark models in {name}: {sorted(set(MODELS) - set(active_models))}")
    keys = {
        model: set(map(tuple, part.loc[part.model == model, ["iso3", "year"]].to_numpy()))
        for model in active_models
    }
    common = set.intersection(*(keys[model] for model in active_models))
    if not common:
        raise ValueError(f"No common country-year cohort for {name}")
    non_ihme_models = [model for model in active_models if model != "IHME GBD 2021"]
    non_ihme_common = set.intersection(*(keys[model] for model in non_ihme_models))
    abm_sources = {
        (row.iso3, int(row.year)): row.abm_calibration_source
        for row in part.loc[part.model.eq("ABM"), ["iso3", "year", "abm_calibration_source"]]
        .drop_duplicates(["iso3", "year"]).itertuples(index=False)
    }
    coverage_rows = []
    for iso3, year in sorted(observed_keys):
        available = {model: (iso3, year) in keys[model] for model in non_ihme_models}
        abm_source = abm_sources.get((iso3, int(year)), "no_abm_forecast")
        coverage_row = {
            "window": name,
            "iso3": iso3,
            "year": int(year),
            "has_abm_forecast": available["ABM"],
            "abm_calibration_source": abm_source,
            "abm_wpp_asfr_fallback": abm_source == "wpp_asfr_fallback",
            "has_neuraltfr_forecast": available["NeuralTFR"],
            "has_pooled_spline_qr_forecast": available["PooledSplineQR"],
            "has_bayestfr_forecast": available["BayesTFR"],
            "missing_models": ";".join(
                model for model in non_ihme_models if not available[model]
            ),
            "in_non_ihme_common_cohort": (iso3, year) in non_ihme_common,
        }
        if STACK_MODEL in available:
            coverage_row["has_fertility_forecast_stack"] = available[STACK_MODEL]
        coverage_rows.append(coverage_row)
    coverage = pd.DataFrame(coverage_rows)
    cohort = pd.DataFrame(sorted(common), columns=["iso3", "year"])
    part = part.merge(cohort, on=["iso3", "year"], validate="many_to_one")
    score_rows, country_rows = [], []
    for model in active_models:
        block = part.loc[part.model == model].copy()
        row = metrics(block) | {"model": model, "window": name}
        if model == "ABM":
            row["abm_empirical_calibration_cells"] = int(block.abm_calibration_source.eq("empirical_tfr").sum())
            row["abm_wpp_fallback_cells"] = int(block.abm_calibration_source.eq("wpp_asfr_fallback").sum())
            row["abm_wpp_fallback_countries"] = int(
                block.loc[block.abm_calibration_source.eq("wpp_asfr_fallback"), "iso3"].nunique()
            )
        block = block.merge(weights, on="iso3", how="left", validate="many_to_one")
        if block.exposure_weight.isna().any():
            raise ValueError("Missing female population exposure weights for evaluated countries")
        row["exposure_weighted_MAE"] = np.average(
            np.abs(block["central"] - block.tfr), weights=block.exposure_weight)
        score_rows.append(row)
        for iso3, country in block.groupby("iso3"):
            country_record = metrics(country) | {"model": model, "window": name, "iso3": iso3}
            country_record["abm_calibration_source"] = (
                str(country.abm_calibration_source.iloc[0]) if model == "ABM" else "not_applicable"
            )
            country_rows.append(country_record)
    abm_common = part.loc[part.model.eq("ABM")]
    summary = {
        "window": name,
        "years": years,
        "n_observed_cells": len(observed_keys),
        "n_cells": len(common),
        "n_excluded_observed_cells": len(observed_keys - common),
        "n_countries": cohort.iso3.nunique(),
        "available_cells_by_model": {model: len(keys[model]) for model in active_models},
        "countries_by_year": cohort.groupby("year").iso3.nunique().to_dict(),
        "abm_calibration_source_cells": {
            str(key): int(value)
            for key, value in abm_common.abm_calibration_source.value_counts().items()
        },
        "abm_wpp_fallback_countries_in_common_cohort": int(
            abm_common.loc[
                abm_common.abm_calibration_source.eq("wpp_asfr_fallback"), "iso3"
            ].nunique()
        ),
    }
    return pd.DataFrame(score_rows), pd.DataFrame(country_rows), summary, coverage


def pairwise(country: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(20261229)
    rows = []
    metrics_to_compare = ("MAE", "RMSE", "sMAPE_pct", "winkler80", "winkler95")
    for window, part in country.groupby("window"):
        for metric in metrics_to_compare:
            wide = part.pivot(index="iso3", columns="model", values=metric)
            model_order = [model for model in [*MODELS, STACK_MODEL] if model in wide.columns]
            for model_a, model_b in combinations(model_order, 2):
                if model_a not in wide or model_b not in wide:
                    continue
                paired = wide[[model_a, model_b]].dropna()
                if len(paired) < 2:
                    continue
                difference = (paired[model_a] - paired[model_b]).to_numpy(float)
                samples = rng.integers(0, len(difference), size=(5000, len(difference)))
                bootstrap = difference[samples].mean(axis=1)
                try:
                    p_value = wilcoxon(difference, zero_method="wilcox").pvalue
                except ValueError:
                    p_value = 1.0
                rows.append({
                    "window": window,
                    "metric": metric,
                    "model_a": model_a,
                    "model_b": model_b,
                    "n_countries": len(difference),
                    "mean_country_difference_A_minus_B": difference.mean(),
                    "bootstrap_ci95_low": np.quantile(bootstrap, .025),
                    "bootstrap_ci95_high": np.quantile(bootstrap, .975),
                    "p_raw": p_value,
                })
    result = pd.DataFrame(rows)
    if not result.empty:
        order = np.argsort(result.p_raw.to_numpy())
        adjusted, running = np.empty(len(result)), 0.0
        for rank, index in enumerate(order):
            running = max(running, (len(result) - rank) * result.iloc[index].p_raw)
            adjusted[index] = min(1.0, running)
        result["p_holm"] = adjusted
    return result

def validate_five_model_forecasts(forecasts: pd.DataFrame, forecast_origin: int) -> None:
    required = {"model", "iso3", "origin", "year", "q025", "q10", "central", "q90", "q975"}
    missing = required - set(forecasts.columns)
    if missing:
        raise ValueError(f"five-model forecast table lacks {sorted(missing)}")
    expected = {
        "ABM": forecast_origin,
        "NeuralTFR": forecast_origin,
        "PooledSplineQR": forecast_origin,
        "BayesTFR": forecast_origin,
        "IHME GBD 2021": 2021,
    }
    present = set(forecasts["model"].dropna().unique())
    if present != set(expected):
        raise ValueError(f"expected exactly {sorted(expected)}, found {sorted(present)}")
    if forecasts.duplicated(["model", "iso3", "origin", "year"]).any():
        raise ValueError("duplicate model/ISO3/origin/year rows")
    for model, origin in expected.items():
        subset = forecasts.loc[forecasts["model"].eq(model)]
        if set(pd.to_numeric(subset["origin"], errors="raise").astype(int)) != {origin}:
            raise ValueError(f"{model} must use origin={origin}")
        if (pd.to_numeric(subset["year"], errors="raise") <= origin).any():
            raise ValueError(f"{model} contains years at or before origin={origin}")
        lower = pd.to_numeric(subset["q025"], errors="raise").to_numpy(float)
        central = pd.to_numeric(subset["central"], errors="raise").to_numpy(float)
        upper = pd.to_numeric(subset["q975"], errors="raise").to_numpy(float)
        if not (np.isfinite(lower).all() and np.isfinite(central).all() and np.isfinite(upper).all()):
            raise ValueError(f"{model} lacks finite central/95% forecasts")
        if not ((lower <= central) & (central <= upper)).all():
            raise ValueError(f"{model} central forecast is outside its 95% bounds")
        if model == "IHME GBD 2021":
            if subset[["q10", "q90"]].notna().any().any():
                raise ValueError("IHME GBD 2021 provides 95% bounds only")
        else:
            values = subset[["q025", "q10", "central", "q90", "q975"]].apply(
                pd.to_numeric, errors="raise"
            ).to_numpy(float)
            if not np.isfinite(values).all():
                raise ValueError(f"{model} lacks finite five-quantile forecasts")
            if (values[:, 1:] < values[:, :-1]).any():
                raise ValueError(f"{model} forecast quantiles cross")


def write_public_outputs(
    outdir: Path,
    scores: pd.DataFrame,
    countries: pd.DataFrame,
    coverage: pd.DataFrame,
    pairs: pd.DataFrame,
    counts: pd.DataFrame,
    forecasts: pd.DataFrame,
) -> None:
    """Write public outputs without redistributing IHME country-level rows."""
    outdir.mkdir(parents=True, exist_ok=True)
    scores.to_csv(outdir / "scores_by_window.csv", index=False)
    countries.loc[countries["model"] != "IHME GBD 2021"].to_csv(
        outdir / "country_scores.csv", index=False
    )
    coverage.to_csv(outdir / "coverage_by_country_year.csv", index=False)
    pairs.to_csv(outdir / "paired_country_bootstrap.csv", index=False)
    counts.to_csv(outdir / "observed_coverage.csv", index=False)
    forecasts.loc[forecasts["model"] != "IHME GBD 2021"].to_csv(
        outdir / "forecasts_non_ihme.csv", index=False
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--abm", type=Path, required=True)
    parser.add_argument("--neural", type=Path, required=True)
    parser.add_argument("--spline", type=Path, required=True)
    parser.add_argument("--ihme-gbd", type=Path, required=True)
    parser.add_argument("--panel", type=Path, default=Path("data/processed/wpp2024_fertility_age.csv.gz"))
    parser.add_argument("--observed", type=Path, default=Path("data/processed/empirical_tfr.csv"))
    parser.add_argument("--outdir", type=Path, default=Path("reports/modern-backtest"))
    parser.add_argument("--cache", type=Path, default=Path(".cache/wpp-vintage"))
    parser.add_argument("--abm-replicates", type=int, default=100)
    parser.add_argument("--origin", type=int, default=ORIGIN)
    parser.add_argument("--wpp-repository", default=WPP_REPOSITORY)
    parser.add_argument("--wpp-commit", default=WPP_COMMIT)
    parser.add_argument("--release", default="WPP2024")
    parser.add_argument("--years", type=int, nargs="+", default=[2024, 2025])
    parser.add_argument("--primary-years", type=int, nargs="+", default=[2024])
    parser.add_argument("--history-neural", type=Path)
    parser.add_argument("--history-spline", type=Path)
    parser.add_argument("--history-abm", type=Path)
    args = parser.parse_args()

    mapping = pd.read_csv(args.panel, usecols=["loc_id", "iso3"])
    mapping["loc_id"] = pd.to_numeric(mapping.loc_id, errors="coerce")
    mapping["iso3"] = mapping.iso3.astype("string").str.strip()
    mapping = mapping.dropna()
    if (mapping.groupby("loc_id").iso3.nunique() > 1).any():
        raise ValueError("WPP loc_id/ISO3 mapping has conflicting codes")
    mapping = mapping.drop_duplicates("loc_id")

    wpp_files, hashes = get_wpp_files(args.cache, args.wpp_repository, args.wpp_commit)
    forecasts = pd.concat([
        import_abm(args.abm, args.origin),
        import_neural(args.neural, mapping, args.origin),
        import_spline(args.spline, args.panel, args.origin),
        import_bayes(wpp_files, mapping, tuple(args.years), args.origin, args.release),
        import_ihme(args.ihme_gbd, args.panel),
    ], ignore_index=True)
    validate_five_model_forecasts(forecasts, args.origin)

    observed_all = pd.read_csv(args.observed)
    history_paths = {
        "NeuralTFR": args.history_neural,
        "PooledSplineQR": args.history_spline,
        "ABM": args.history_abm,
    }
    supplied_history = [path is not None for path in history_paths.values()]
    stack_manifest = None
    stack_coverage = None
    stack_validation = pd.DataFrame()
    stack_bootstrap = pd.DataFrame()
    stack_holdout_scores = pd.DataFrame()
    stack_holdout_bootstrap = pd.DataFrame()
    stack_holdout_split = None
    if any(supplied_history):
        if not all(supplied_history):
            raise ValueError("provide all three --history-neural/--history-spline/--history-abm files")
        historical_forecasts = pd.concat(
            [pd.read_csv(path) for path in history_paths.values()],
            ignore_index=True,
        )
        historical_wide = historical_forecast_wide(historical_forecasts, observed_all)
        stack_manifest = fit_horizon_weights(historical_wide, args.origin)
        stack_validation = historical_rolling_validation(
            historical_forecasts, observed_all, origins=(2000, 2006)
        )
        stack_bootstrap = historical_country_bootstrap(
            historical_forecasts, observed_all, origins=(2000, 2006),
            replicates=5000, seed=1234,
        )
        (
            stack_holdout_scores,
            stack_holdout_bootstrap,
            stack_holdout_split,
        ) = historical_country_holdout_validation(
            historical_forecasts,
            observed_all,
            origins=(2000, 2006),
            holdout_fraction=0.20,
            seed=20261230,
            bootstrap_replicates=5000,
        )
        stack_forecasts, stack_coverage = blend_forecasts(forecasts, stack_manifest)
        forecasts = pd.concat([forecasts, stack_forecasts], ignore_index=True)
        args.outdir.mkdir(parents=True, exist_ok=True)
        (args.outdir / "ensemble_weights.json").write_text(
            json.dumps(stack_manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (args.outdir / "ensemble_coverage.json").write_text(
            json.dumps(stack_coverage, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        stack_validation.to_csv(
            args.outdir / "ensemble_historical_validation.csv", index=False
        )
        stack_bootstrap.to_csv(
            args.outdir / "ensemble_country_bootstrap.csv", index=False
        )
        stack_holdout_scores.to_csv(
            args.outdir / "ensemble_country_holdout_scores.csv", index=False
        )
        stack_holdout_bootstrap.to_csv(
            args.outdir / "ensemble_country_holdout_bootstrap.csv", index=False
        )
        (args.outdir / "ensemble_country_holdout_split.json").write_text(
            json.dumps(stack_holdout_split, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    observed = observed_all.copy()
    if "is_observed" in observed:
        observed = observed.loc[
            observed.is_observed.astype(str).str.lower().isin(["true", "1"])
        ]
    observed = observed.loc[
        (observed.year > args.origin) & observed.year.isin(args.years),
        ["iso3", "year", "tfr"],
    ]
    observed["year"] = pd.to_numeric(observed.year, errors="raise").astype(int)
    observed["tfr"] = pd.to_numeric(observed.tfr, errors="coerce")
    observed = observed.dropna().groupby(["iso3", "year"], as_index=False).tfr.median()
    if observed.empty:
        raise ValueError(f"No observed TFR after origin={args.origin} in {args.years}")
    available = sorted(observed.year.unique().tolist())
    primary = [year for year in args.primary_years if year in available]
    sparse = [year for year in args.years if year in available and year not in primary]
    windows = {
        "primary": primary,
        "extended": [year for year in args.years if year in available],
        "sparse": sparse,
    }

    panel = pd.read_csv(args.panel, usecols=[
        "iso3", "year", "age", "female_exposure_thousands"
    ])
    reproductive_exposure = panel.loc[
        (panel.year == args.origin) & panel.age.between(15, 49)
    ].copy()
    if reproductive_exposure.duplicated(["iso3", "age"]).any():
        raise ValueError("WPP female exposure contains duplicate ISO3/age rows at forecast origin")
    weights = (
        reproductive_exposure.groupby("iso3")
        .agg(
            exposure_weight=("female_exposure_thousands", lambda values: values.sum(min_count=35)),
            age_groups=("age", "nunique"),
        )
        .reset_index()
    )
    if weights["age_groups"].ne(35).any() or weights["exposure_weight"].isna().any():
        raise ValueError("WPP origin-year exposure weights require all 35 ages from 15 through 49")
    if not np.isfinite(weights["exposure_weight"]).all() or (weights["exposure_weight"] <= 0).any():
        raise ValueError("WPP female exposure weights must be finite and positive")
    weights = weights.drop(columns="age_groups")

    score_frames, country_frames, coverage_frames, summaries = [], [], [], []
    for name, years in windows.items():
        if years:
            scores, countries, summary, coverage = score_window(
                forecasts, observed, weights, years, name
            )
            score_frames.append(scores)
            country_frames.append(countries)
            coverage_frames.append(coverage)
            summaries.append(summary)
    for year in available:
        scores, countries, summary, coverage = score_window(
            forecasts, observed, weights, [year], f"year_{year}"
        )
        score_frames.append(scores)
        country_frames.append(countries)
        coverage_frames.append(coverage)
        summaries.append(summary)

    scores = pd.concat(score_frames, ignore_index=True)
    countries = pd.concat(country_frames, ignore_index=True)
    coverage = pd.concat(coverage_frames, ignore_index=True)
    pairs = pairwise(countries)
    counts = observed.groupby("year", as_index=False).agg(
        countries=("iso3", "nunique"), rows=("tfr", "size")
    )

    write_public_outputs(
        args.outdir, scores, countries, coverage, pairs, counts, forecasts
    )
    manifest = {
        "origin": args.origin,
        "WPP_repository": args.wpp_repository,
        "WPP_commit": args.wpp_commit,
        "WPP_release": args.release,
        "WPP_point_functional": "mean trajectory" if args.release == "WPP2024" else "median trajectory",
        "WPP_sha256": hashes,
        "NeuralTFR_and_PooledSplineQR_commit": "376fb7611a368f9e79d739a36612981cc35e77d7",
        "IHME_GBD_source_sha256": hashlib.sha256(args.ihme_gbd.read_bytes()).hexdigest(),
        "pooled_spline_prediction_sha256": hashlib.sha256(args.spline.read_bytes()).hexdigest(),
        "model_origins": {
            "ABM": args.origin,
            "NeuralTFR": args.origin,
            "PooledSplineQR": args.origin,
            "BayesTFR": args.origin,
            "IHME GBD 2021": 2021,
        },
        "ihme_output_policy": (
            "IHME country-year forecast rows and country-level scores are not exported; "
            "only aggregate model metrics and paired aggregate statistics are published."
        ),
        "ABM_replicates": args.abm_replicates,
        "ABM_agents_per_age": 32,
        "ABM_central_functional": "median of stochastic simulation replicates",
        "ABM_calibration_source_counts_by_window": {
            summary["window"]: {
                "cells": summary["abm_calibration_source_cells"],
                "wpp_fallback_countries_in_five_model_cohort": summary["abm_wpp_fallback_countries_in_common_cohort"],
            }
            for summary in summaries
        },
        "observed_countries_by_year": counts.set_index("year").countries.to_dict(),
        "cohorts": summaries,
        "vintage_note": (
            f"ABM, NeuralTFR, PooledSplineQR and BayesTFR use forecast origin {args.origin}; "
            "IHME GBD 2021 uses origin 2021. All five are aligned by calendar year, not by "
            "identical information cutoff. Historical inputs are current/revised, not fully "
            "frozen real-time vintages."
        ),
    }
    if stack_manifest is not None:
        manifest["FertilityForecastStack"] = {
            "weight_manifest": stack_manifest,
            "coverage": stack_coverage,
            "historical_validation": "ensemble_historical_validation.csv",
            "country_cluster_bootstrap": "ensemble_country_bootstrap.csv",
            "history_input_sha256": {
                name: hashlib.sha256(path.read_bytes()).hexdigest()
                for name, path in history_paths.items()
            },
            "training_cutoff": f"observed target year < {args.origin}",
            "validation_origins": [2000, 2006],
            "bootstrap_replicates": 5000,
            "country_holdout_scores": "ensemble_country_holdout_scores.csv",
            "country_holdout_bootstrap": "ensemble_country_holdout_bootstrap.csv",
            "country_holdout_split": stack_holdout_split,
        }
    (args.outdir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    lines = [
        "# Современный backtest TFR: пять внешних моделей и FertilityForecastStack",
        "",
        f"Forecast origin ABM/NeuralTFR/PooledSplineQR/BayesTFR — {args.origin}; IHME GBD 2021 — origin 2021.",
        f"WPP release — {args.release}; primary observed window — {primary}.",
        f"ABM v0.2: {args.abm_replicates} independent stochastic replicates, 32 representatives per age.",
        f"NeuralTFR: {forecasts.loc[forecasts.model == 'NeuralTFR', 'release'].iloc[0]}.",
        f"PooledSplineQR: {forecasts.loc[forecasts.model == 'PooledSplineQR', 'release'].iloc[0]}.",
        f"BayesTFR: published {args.release} vintage; central functional is the mean trajectory for WPP2024.",
        "IHME GBD: published Reference scenario; central value is the source val field, with 95% bounds only.",
        "ABM calibration source is tracked per country-year. WPP-ASFR fallback trajectories are distinguished from empirical-TFR calibrated trajectories and their counts in the five-model cohort are shown below.",
        "",
        "## Метрики на общей выборке всех доступных методов",
        "",
        "| Окно | Модель | Стран | Ячеек | MAE | RMSE | sMAPE | Bias | Покрытие 80% | Покрытие 95% | Winkler 80 | Winkler 95 | Взвешенный MAE |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    if stack_manifest is not None:
        lines += [
            "",
            "## FertilityForecastStack: leakage-safe horizon-banded quantile ensemble",
            "",
            f"Training targets are strictly before origin {args.origin}; latest training target year: {stack_manifest['training_target_year_max']}.",
            "Weights minimize country-balanced MAE with simplex constraints and shrinkage toward equal weights. Weights are fitted separately for horizons 1–5, 6–10 and 11–15 years; sparse bands fall back to global weights.",
            "Rows with fewer available base forecasts use renormalized weights over the available components. The output records component_count and components_used; one-model fallback rows are not treated as three-model ensemble evidence.",
            "",
            "| Rolling origin | Model | Countries | Cells | MAE | RMSE | Bias |",
            "|---:|---|---:|---:|---:|---:|---:|",
        ]
        for row in stack_validation.sort_values(["origin", "model"]).itertuples(index=False):
            lines.append(
                f"| {row.origin} | {row.model} | {row.n_countries} | {row.n_cells} | "
                f"{row.MAE:.4f} | {row.RMSE:.4f} | {row.bias:+.4f} |"
            )
        lines += [
            "",
            "Paired 95% confidence intervals resample whole ISO3 country clusters; country-years within each country are kept together.",
            "",
            "| Origin | Baseline | Countries | Stack − baseline country-macro MAE | 95% CI | P(stack MAE lower) |",
            "|---:|---|---:|---:|---:|---:|",
        ]
        for row in stack_bootstrap.itertuples(index=False):
            lines.append(
                f"| {row.origin} | {row.baseline_model} | {row.n_countries} | "
                f"{row.stack_minus_baseline_country_macro_mae:+.4f} | "
                f"[{row.mae_ci95_low:+.4f}; {row.mae_ci95_high:+.4f}] | "
                f"{row.bootstrap_probability_stack_lower_mae:.3f} |"
            )
        lines += [
            "",
            "## Country-held-out validation",
            "",
            f"Holdout: {stack_holdout_split['holdout_country_count']} countries; weight fitting: {stack_holdout_split['training_country_count']} other countries; deterministic seed {stack_holdout_split['holdout_seed']}. No held-out country's target values enter weight fitting.",
            "",
            "| Origin | Model | Held-out countries | Cells | MAE | RMSE | Country-macro MAE |",
            "|---:|---|---:|---:|---:|---:|---:|",
        ]
        for row in stack_holdout_scores.sort_values(["origin", "model"]).itertuples(index=False):
            lines.append(
                f"| {row.origin} | {row.model} | {row.n_countries} | {row.n_cells} | "
                f"{row.MAE:.4f} | {row.RMSE:.4f} | {row.country_macro_MAE:.4f} |"
            )
        lines += [
            "",
            "| Origin | Baseline | Held-out countries | Stack − baseline country-macro MAE | 95% CI | P(stack MAE lower) |",
            "|---:|---|---:|---:|---:|---:|",
        ]
        for row in stack_holdout_bootstrap.itertuples(index=False):
            lines.append(
                f"| {row.origin} | {row.baseline_model} | {row.n_countries} | "
                f"{row.stack_minus_baseline_country_macro_mae:+.4f} | "
                f"[{row.mae_ci95_low:+.4f}; {row.mae_ci95_high:+.4f}] | "
                f"{row.bootstrap_probability_stack_lower_mae:.3f} |"
            )
        lines += [
            "",
            "The historical validation origins are retrospective pseudo-real-time tests using current revised source vintages. The country-held-out split is deterministic, and the same held-out countries are scored at each origin. These are candidate diagnostics, not a fully vintage-frozen historical forecast test.",
            "",
        ]
    for row in scores.sort_values(["window", "model"]).itertuples(index=False):
        def shown(value, digits=4):
            return "n/a" if pd.isna(value) else f"{value:.{digits}f}"
        lines.append(
            f"| {row.window} | {row.model} | {row.n_countries} | {row.n_cells} | "
            f"{shown(row.MAE)} | {shown(row.RMSE)} | {shown(row.sMAPE_pct, 2)}% | "
            f"{shown(row.bias)} | {shown(row.coverage80_pct, 1)}% | "
            f"{shown(row.coverage95_pct, 1)}% | {shown(row.winkler80)} | "
            f"{shown(row.winkler95)} | {shown(row.exposure_weighted_MAE)} |"
        )
    lines += [
        "",
        "## Pinball loss and quantile calibration — primary 2024 cohort",
        "",
        "For nominal quantile q, the empirical fraction of observed TFR values at or below the predicted q-quantile should be close to q. Lower pinball loss is better. Median (50%) pinball/calibration is reported only for methods whose central forecast is the 50th quantile (ABM, NeuralTFR and PooledSplineQR); it is n/a for WPP2024 BayesTFR's mean trajectory and IHME's source val.",
        "",
        "| Модель | PB 2.5% | PB 10% | PB 50% | PB 90% | PB 97.5% | Below Q2.5 | Below Q10 | Below Q50 | Below Q90 | Below Q97.5 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    primary_scores = scores.loc[scores["window"].eq("primary")]
    for row in primary_scores.sort_values("model").itertuples(index=False):
        def shown_percent(value):
            return "n/a" if pd.isna(value) else f"{100 * value:.1f}%"
        lines.append(
            f"| {row.model} | {shown(row.pinball025)} | {shown(row.pinball10)} | "
            f"{shown(row.pinball50)} | {shown(row.pinball90)} | {shown(row.pinball975)} | "
            f"{shown_percent(row.calibration025)} | {shown_percent(row.calibration10)} | "
            f"{shown_percent(row.calibration50)} | {shown_percent(row.calibration90)} | "
            f"{shown_percent(row.calibration975)} |"
        )
    lines += [
        "",
        "IHME GBD publishes 95% uncertainty bounds only. Its 80% coverage/Winkler values, q10/q90 pinball losses and Q10/Q90 calibration are intentionally n/a; they are not derived from the 95% interval.",
        "",
        "## Аудит общей выборки",
        "",
        "| Окно | Фактических ячеек | ABM | NeuralTFR | PooledSplineQR | BayesTFR | IHME GBD | Общих ячеек | Исключено | ABM WPP fallback стран |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for summary in summaries:
        available_cells = summary["available_cells_by_model"]
        lines.append(
            f"| {summary['window']} | {summary['n_observed_cells']} | "
            f"{available_cells['ABM']} | {available_cells['NeuralTFR']} | "
            f"{available_cells['PooledSplineQR']} | {available_cells['BayesTFR']} | "
            f"{available_cells['IHME GBD 2021']} | {summary['n_cells']} | "
            f"{summary['n_excluded_observed_cells']} | "
            f"{summary['abm_wpp_fallback_countries_in_common_cohort']} |"
        )
    lines += [
        "",
        "coverage_by_country_year.csv records observed country-year rows, non-IHME model availability and ABM calibration source. It does not expose country-level IHME forecast availability or values.",
        "",
        "## Доступные фактические данные",
        "",
        "| Год | Стран | Строк |",
        "|---:|---:|---:|",
    ]
    for row in counts.itertuples(index=False):
        lines.append(f"| {row.year} | {row.countries} | {row.rows} |")
    lines += [
        "",
        "## Парные страновые сравнения",
        "",
        "Разность — средняя страновая метрика модели A минус модели B; для ошибок/score отрицательное значение лучше для A. Интервалы — bootstrap по странам. Holm p корректирует единое семейство тестов по всем окнам, метрикам и доступным парам.",
        "",
        "| Окно | Метрика | Сравнение | A − B | 95% bootstrap CI | Holm p | Стран |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for row in pairs.itertuples(index=False):
        lines.append(
            f"| {row.window} | {row.metric} | {row.model_a} − {row.model_b} | "
            f"{row.mean_country_difference_A_minus_B:+.4f} | "
            f"[{row.bootstrap_ci95_low:+.4f}; {row.bootstrap_ci95_high:+.4f}] | "
            f"{row.p_holm:.4g} | {row.n_countries} |"
        )
    lines += [
        "",
        "## Ограничения",
        "",
        "1. Это краткосрочный retrospective score на реальных наблюдениях 2024–2025, не равный по информационным срезам tournament: ABM, NeuralTFR, PooledSplineQR and WPP BayesTFR use origin 2023; IHME GBD uses origin 2021.",
        "2. The 2025 sample is sparse. The primary 2024 common cohort is the main comparison; the extended 2024–2025 window and year-specific 2025 result are secondary/descriptive.",
        "3. Central forecast functionals differ: ABM simulation median, NeuralTFR seed-ensemble median, PooledSplineQR median quantile, WPP2024 BayesTFR mean trajectory, and IHME GBD source val central estimate. The IHME val column is not relabelled as a posterior median.",
        "4. Uncertainty constructions differ. ABM intervals quantify simulation variation conditional on fixed behavioural priors; NeuralTFR and PooledSplineQR are direct quantile forecasts; WPP BayesTFR intervals are posterior prediction intervals; IHME supplies 95% uncertainty bounds only.",
        "5. ABM's 100 replicates still give Monte Carlo error in extreme quantiles and do not capture parameter, data-vintage or structural uncertainty.",
        "6. The exposure-weighted MAE uses female exposure ages 15–49 at origin year 2023 for all models, so country weighting is held constant across forecast vintages.",
        "",
        "## IHME source restriction",
        "",
        "IHME GBD country-year forecast rows and country-level scores are kept in the ephemeral workflow memory only. They are not written to the public Actions artifact. The published files contain aggregate scores, paired aggregate statistics, and model-availability metadata only.",
        'Required attribution: "Source: Institute for Health Metrics and Evaluation. Used with permission. All rights reserved."',
        "",
        f"{args.release} source: {args.wpp_repository}@{args.wpp_commit}. NeuralTFR/PooledSplineQR source: 376fb7611a368f9e79d739a36612981cc35e77d7. IHME source SHA-256: {hashlib.sha256(args.ihme_gbd.read_bytes()).hexdigest()}.",
        "",
    ]
    report = "\n".join(lines)
    (args.outdir / "README.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
