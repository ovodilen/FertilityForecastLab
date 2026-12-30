#!/usr/bin/env python3
"""Detailed four-model historical backtest on one common observed cohort."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

MODELS = {"ABM-reconstruction", "NeuralTFR", "PooledSplineQR", "BayesTFR"}
ORIGINS = {1995, 2000, 2006}
QUANTILES = {
    "q025": 0.025,
    "q10": 0.10,
    "median": 0.50,
    "q90": 0.90,
    "q975": 0.975,
}


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def common_observed_cohort(
    observed: pd.DataFrame,
    forecasts: pd.DataFrame,
    wpp: pd.DataFrame,
) -> tuple[pd.DataFrame, dict]:
    required_observed = {"iso3", "year", "tfr"}
    required_forecasts = {"model", "iso3", "origin", "year", *QUANTILES}
    required_wpp = {"iso3", "year", "age", "female_exposure_thousands"}
    if missing := required_observed - set(observed.columns):
        raise ValueError(f"observed panel lacks {sorted(missing)}")
    if missing := required_forecasts - set(forecasts.columns):
        raise ValueError(f"forecast panel lacks {sorted(missing)}")
    if missing := required_wpp - set(wpp.columns):
        raise ValueError(f"WPP panel lacks {sorted(missing)}")

    forecasts = forecasts.copy()
    forecasts["origin"] = pd.to_numeric(forecasts["origin"], errors="raise").astype(int)
    forecasts["year"] = pd.to_numeric(forecasts["year"], errors="raise").astype(int)
    actual_models = set(forecasts["model"].dropna().unique())
    if actual_models != MODELS:
        raise ValueError(f"expected exactly {sorted(MODELS)}, found {sorted(actual_models)}")
    if forecasts.duplicated(["model", "iso3", "origin", "year"]).any():
        raise ValueError("duplicate model/ISO3/origin/year forecast rows")
    for model in MODELS:
        model_rows = forecasts.loc[forecasts["model"].eq(model)]
        if set(model_rows["origin"]) != ORIGINS:
            raise ValueError(f"{model} must have origins {sorted(ORIGINS)}")
        values = model_rows[list(QUANTILES)].apply(pd.to_numeric, errors="raise").to_numpy(float)
        if not np.isfinite(values).all():
            raise ValueError(f"{model} has non-finite quantile forecasts")
        if (values[:, 1:] < values[:, :-1]).any():
            raise ValueError(f"{model} has crossing forecast quantiles")

    annual_observed = (
        observed[["iso3", "year", "tfr"]]
        .dropna(subset=["tfr"])
        .groupby(["iso3", "year"], as_index=False)["tfr"]
        .median()
    )
    matched = forecasts.merge(
        annual_observed, on=["iso3", "year"], how="inner", validate="many_to_one"
    )
    cells_by_model = {
        model: set(
            map(
                tuple,
                rows[["iso3", "origin", "year"]].itertuples(index=False, name=None),
            )
        )
        for model, rows in matched.groupby("model")
    }
    common = set.intersection(*(cells_by_model[model] for model in sorted(MODELS)))
    if not common:
        raise ValueError("the four models have no common observed country-origin-year cells")
    if {cell[1] for cell in common} != ORIGINS:
        raise ValueError("the common observed cohort must retain all three historical origins")

    keys = ["iso3", "origin", "year"]
    common_index = pd.MultiIndex.from_tuples(sorted(common), names=keys)
    scored = matched.set_index(keys).loc[common_index].reset_index()
    scored["lead"] = scored["year"] - scored["origin"]
    scored["fertility_band"] = pd.cut(
        scored["tfr"],
        bins=[-np.inf, 1.5, 2.1, np.inf],
        labels=["low_<1.5", "near_replacement_1.5_to_<2.1", "high_>=2.1"],
        right=False,
    )

    wpp = wpp.copy()
    wpp["year"] = pd.to_numeric(wpp["year"], errors="raise").astype(int)
    wpp["age"] = pd.to_numeric(wpp["age"], errors="raise").astype(int)
    wpp["female_exposure_thousands"] = pd.to_numeric(
        wpp["female_exposure_thousands"], errors="coerce"
    )
    reproductive = wpp.loc[wpp["age"].between(15, 49)].copy()
    if reproductive.duplicated(["iso3", "year", "age"]).any():
        raise ValueError("WPP female exposure has duplicate ISO3/year/age rows")
    weights = (
        reproductive.groupby(["iso3", "year"])
        .agg(
            female_exposure_thousands=(
                "female_exposure_thousands",
                lambda values: values.sum(min_count=35),
            ),
            age_groups=("age", "nunique"),
        )
        .reset_index()
    )
    weights = weights.loc[weights["age_groups"].eq(35)].drop(columns="age_groups")
    if weights.duplicated(["iso3", "year"]).any():
        raise ValueError("WPP exposure weights are not unique by ISO3/year")
    scored = scored.merge(
        weights, on=["iso3", "year"], how="left", validate="many_to_one"
    )
    missing_weight = scored["female_exposure_thousands"].isna()
    if missing_weight.any() or (scored["female_exposure_thousands"] <= 0).any():
        bad = scored.loc[missing_weight | scored["female_exposure_thousands"].le(0), [
            "iso3", "origin", "year"
        ]].drop_duplicates()
        raise ValueError(
            "WPP lacks positive age-15–49 female exposure for common evaluation cells: "
            f"{bad.head(10).to_dict('records')}"
        )

    manifest = {
        "models": sorted(MODELS),
        "origins": sorted(ORIGINS),
        "horizon_years": 15,
        "common_country_origin_year_cells": int(len(common)),
        "common_countries": int(scored["iso3"].nunique()),
        "common_country_origin_year_rows_with_models": int(len(scored)),
        "common_year_range": [
            int(scored["year"].min()),
            int(scored["year"].max()),
        ],
        "forecast_leads": sorted(map(int, scored["lead"].unique())),
        "fertility_bands": {
            str(key): int(value)
            for key, value in scored.groupby("fertility_band", observed=False)["iso3"].nunique().items()
        },
        "exposure_weight_definition": (
            "WPP2024 female person-years/exposure, sum of ages 15–49 for the target "
            "calendar year; weighting is used only for evaluation, not model training."
        ),
    }
    return scored, manifest


def _symmetric_mape(y: np.ndarray, p: np.ndarray) -> np.ndarray:
    denominator = np.abs(y) + np.abs(p)
    return np.divide(
        200.0 * np.abs(y - p),
        denominator,
        out=np.zeros_like(denominator, dtype=float),
        where=denominator > 0,
    )


def _pinball(y: np.ndarray, p: np.ndarray, tau: float) -> np.ndarray:
    error = y - p
    return np.maximum(tau * error, (tau - 1.0) * error)


def _interval_score(
    y: np.ndarray, lower: np.ndarray, upper: np.ndarray, alpha: float
) -> np.ndarray:
    return (
        upper - lower
        + (2.0 / alpha) * (lower - y) * (y < lower)
        + (2.0 / alpha) * (y - upper) * (y > upper)
    )


def score_group(group: pd.DataFrame, weighted: bool = False) -> dict:
    y = group["tfr"].to_numpy(float)
    median = group["median"].to_numpy(float)
    q025 = group["q025"].to_numpy(float)
    q10 = group["q10"].to_numpy(float)
    q90 = group["q90"].to_numpy(float)
    q975 = group["q975"].to_numpy(float)
    if weighted:
        weights = group["female_exposure_thousands"].to_numpy(float)
        weights = weights / weights.sum()
    else:
        weights = np.full(len(group), 1.0 / len(group))

    def avg(values: np.ndarray) -> float:
        return float(np.average(values, weights=weights))

    return {
        "country_years": int(len(group)),
        "countries": int(group["iso3"].nunique()),
        "total_female_exposure_millions": float(
            group.groupby(["iso3", "year"])["female_exposure_thousands"].first().sum()
            / 1000.0
        ),
        "MAE": avg(np.abs(y - median)),
        "RMSE": float(np.sqrt(avg(np.square(y - median)))),
        "sMAPE_pct": avg(_symmetric_mape(y, median)),
        "bias_forecast_minus_observed": avg(median - y),
        "coverage_80": avg(((y >= q10) & (y <= q90)).astype(float)),
        "coverage_95": avg(((y >= q025) & (y <= q975)).astype(float)),
        "coverage_gap_80": avg(((y >= q10) & (y <= q90)).astype(float)) - 0.80,
        "coverage_gap_95": avg(((y >= q025) & (y <= q975)).astype(float)) - 0.95,
        "mean_width_80": avg(q90 - q10),
        "mean_width_95": avg(q975 - q025),
        "interval_score_80": avg(_interval_score(y, q10, q90, 0.20)),
        "interval_score_95": avg(_interval_score(y, q025, q975, 0.05)),
        "pinball_025": avg(_pinball(y, q025, 0.025)),
        "pinball_10": avg(_pinball(y, q10, 0.10)),
        "pinball_50": avg(_pinball(y, median, 0.50)),
        "pinball_90": avg(_pinball(y, q90, 0.90)),
        "pinball_975": avg(_pinball(y, q975, 0.975)),
        "quantile_cdf_025": avg((y <= q025).astype(float)),
        "quantile_cdf_10": avg((y <= q10).astype(float)),
        "quantile_cdf_50": avg((y <= median).astype(float)),
        "quantile_cdf_90": avg((y <= q90).astype(float)),
        "quantile_cdf_975": avg((y <= q975).astype(float)),
    }


def _summary_table(frame: pd.DataFrame, keys: list[str], weighted: bool = False) -> pd.DataFrame:
    rows = []
    grouped = frame.groupby([*keys, "model"], dropna=False, observed=True)
    for labels, group in grouped:
        if not isinstance(labels, tuple):
            labels = (labels,)
        record = dict(zip([*keys, "model"], labels, strict=True))
        record.update(score_group(group, weighted=weighted))
        rows.append(record)
    return pd.DataFrame(rows)


def quantile_calibration(frame: pd.DataFrame, by_lead: bool = False) -> pd.DataFrame:
    groups = ["model", "lead"] if by_lead else ["model"]
    rows = []
    for labels, group in frame.groupby(groups, dropna=False):
        if not isinstance(labels, tuple):
            labels = (labels,)
        for column, nominal in QUANTILES.items():
            y = group["tfr"].to_numpy(float)
            prediction = group[column].to_numpy(float)
            weights = group["female_exposure_thousands"].to_numpy(float)
            rows.append({
                **dict(zip(groups, labels, strict=True)),
                "quantile": column,
                "nominal_probability": nominal,
                "mean_predicted_quantile": float(prediction.mean()),
                "empirical_fraction_below": float(np.mean(y <= prediction)),
                "exposure_weighted_fraction_below": float(np.average(
                    y <= prediction, weights=weights
                )),
                "calibration_error": float(np.mean(y <= prediction) - nominal),
                "weighted_calibration_error": float(np.average(
                    y <= prediction, weights=weights
                ) - nominal),
                "country_years": int(len(group)),
                "countries": int(group["iso3"].nunique()),
            })
    return pd.DataFrame(rows)


def _markdown_table(frame: pd.DataFrame, decimals: int = 4) -> str:
    if frame.empty:
        return "_No rows._"
    columns = list(frame.columns)
    values = []
    for row in frame.itertuples(index=False, name=None):
        values.append([
            f"{value:.{decimals}f}" if isinstance(value, (float, np.floating))
            else str(value)
            for value in row
        ])
    widths = [
        max(len(str(column)), *(len(row[index]) for row in values))
        for index, column in enumerate(columns)
    ]
    lines = [
        "| " + " | ".join(str(c).ljust(widths[i]) for i, c in enumerate(columns)) + " |",
        "| " + " | ".join("-" * width for width in widths) + " |",
    ]
    lines.extend(
        "| " + " | ".join(value.ljust(widths[i]) for i, value in enumerate(row)) + " |"
        for row in values
    )
    return "\n".join(lines)


def analyze(
    observed_path: Path,
    forecasts_path: Path,
    wpp_path: Path,
    out_dir: Path,
) -> dict:
    observed = pd.read_csv(observed_path, usecols=["iso3", "year", "tfr"])
    forecasts = pd.read_csv(forecasts_path)
    wpp = pd.read_csv(
        wpp_path,
        usecols=["iso3", "year", "age", "female_exposure_thousands"],
    )
    scored, manifest = common_observed_cohort(observed, forecasts, wpp)
    out_dir.mkdir(parents=True, exist_ok=True)

    pooled = _summary_table(scored, [])
    weighted = _summary_table(scored, [], weighted=True)
    by_origin = _summary_table(scored, ["origin"])
    by_lead = _summary_table(scored, ["lead"])
    by_fertility = _summary_table(scored, ["fertility_band"])
    country = _summary_table(scored, ["iso3"])

    pooled.to_csv(out_dir / "scores_equal_country_year.csv", index=False)
    weighted.to_csv(out_dir / "scores_female_exposure_weighted.csv", index=False)
    by_origin.to_csv(out_dir / "scores_by_origin_detailed.csv", index=False)
    by_lead.to_csv(out_dir / "scores_by_lead.csv", index=False)
    by_fertility.to_csv(out_dir / "scores_by_fertility_band.csv", index=False)
    country.to_csv(out_dir / "country_scores_detailed.csv", index=False)
    quantile_calibration(scored).to_csv(
        out_dir / "quantile_calibration.csv", index=False
    )
    quantile_calibration(scored, by_lead=True).to_csv(
        out_dir / "quantile_calibration_by_lead.csv", index=False
    )

    manifest.update({
        "observed_sha256": file_sha256(observed_path),
        "forecasts_sha256": file_sha256(forecasts_path),
        "wpp_panel_sha256": file_sha256(wpp_path),
    })
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# Detailed historical comparison of four fertility forecasting models",
        "",
        "This analysis supplements the primary report with population-exposure-weighted scores, lead-time and observed-fertility strata, five-quantile calibration, and forecast bias. It does not change model forecasts or the common evaluation cohort.",
        "",
        "## Cohort and weighting",
        "",
        f"- Models: {', '.join(manifest['models'])}.",
        f"- Origins: {', '.join(map(str, manifest['origins']))}; direct horizon: 15 years.",
        f"- Common observed country-origin-year cells: {manifest['common_country_origin_year_cells']:,}.",
        f"- Common countries in the union of the three origin cohorts: {manifest['common_countries']:,}.",
        "- Equal-country-year metrics assign the same weight to each matched country-year cell.",
        "- Female-exposure-weighted metrics weight each country-year by WPP2024 female exposure/person-years at ages 15–49 in the target year. This affects evaluation only; those weights are not model inputs.",
        "- Fertility bands use observed TFR: <1.5, 1.5–2.1, and >2.1 births per woman.",
        "",
        "## Equal-weight pooled scores",
        "",
        _markdown_table(pooled),
        "",
        "## Female-exposure-weighted scores",
        "",
        _markdown_table(weighted),
        "",
        "## Scores by forecast origin",
        "",
        _markdown_table(by_origin),
        "",
        "## Error and calibration by forecast lead",
        "",
        "This table shows whether accuracy and predictive intervals deteriorate as the horizon lengthens.",
        "",
        _markdown_table(by_lead),
        "",
        "## Scores by observed fertility level",
        "",
        _markdown_table(by_fertility),
        "",
        "## Quantile calibration",
        "",
        "For a calibrated nominal quantile q, the fraction of observed TFR values at or below the predicted q-quantile should be approximately q. These are unconditional empirical checks; they do not prove conditional calibration within every country or cohort.",
        "",
        _markdown_table(quantile_calibration(scored)),
        "",
        "## Interpretation limits",
        "",
        "- The common cohort uses the intersection of valid observed cells across all four methods; it is not representative of countries excluded by any model.",
        "- The backtest is origin-cut using current revised source vintages, not a fully archived pseudo-real-time data vintage reconstruction.",
        "- Female-exposure weighting answers a different question from equal-country weighting; both are reported and neither replaces the other.",
        "- Region-level analysis is not emitted because the current normalized WPP panel stores ISO3, country, age and year but no harmonized region field. Do not infer regions from country names.",
        "- ABM uses only 10 stochastic replicates; its extreme 2.5%/97.5% quantiles are noisy and its intervals omit behavioural-parameter and structural uncertainty.",
        "- NeuralTFR, PooledSplineQR and BayesTFR use recorded upstream forecast outputs in this historical benchmark.",
        "- Pairwise statistical inference is reported separately in paired_comparisons.csv. Bootstrap resampling is clustered by country, not by country-year.",
        "",
        "## Reproducibility",
        "",
        "Input SHA-256 digests and the exact common cohort definition are recorded in manifest.json. CSV outputs alongside this report contain the complete pooled, lead-wise, origin-wise, fertility-band, country-level and quantile-calibration tables.",
        "",
    ]
    (out_dir / "README.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observed", type=Path, required=True)
    parser.add_argument("--forecasts", type=Path, required=True)
    parser.add_argument("--wpp-panel", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=Path("reports/global-backtest-detailed"))
    args = parser.parse_args()
    analyze(args.observed, args.forecasts, args.wpp_panel, args.out_dir)


if __name__ == "__main__":
    main()
