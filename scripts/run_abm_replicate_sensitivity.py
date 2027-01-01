#!/usr/bin/env python3
"""Measure ABM forecast and interval stability as replicate count increases."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from fertility_lab.abm import (
    ABMConfig,
    _initial_state_seed,
    _replicate_seed,
    calibrate_asfr_to_observed_tfr,
    make_initial_agents,
    simulate_replicate,
)
from fertility_lab.hfd_parity import load_hfd_parity_distribution_for_run
from fertility_lab.metrics import (
    interval_coverage,
    interval_score,
    mae,
    pinball_loss,
    rmse,
    smape,
)

DEFAULT_COUNTRIES = [
    "HKG", "LVA", "POL", "RUS", "USA", "BRA",
    "TUR", "IND", "PHL", "GHA", "NGA", "SUR",
]
DEFAULT_ORIGINS = [1995, 2000, 2006]
DEFAULT_REPLICATE_COUNTS = [10, 50, 100, 250, 500]
KEYS = ["iso3", "origin", "year"]
QUANTILES = ["q025", "q10", "median", "q90", "q975"]


def load_config(path: Path, agents_per_age: int, seed: int) -> ABMConfig:
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["agents_per_age"] = agents_per_age
    raw["seed"] = seed
    tuple_fields = {
        "desired_children_probabilities", "education_probabilities",
        "income_probabilities", "behavior_probabilities", "behavior_effects",
    }
    for key in tuple_fields & raw.keys():
        raw[key] = tuple(raw[key])
    allowed = ABMConfig.__dataclass_fields__
    return ABMConfig(**{key: value for key, value in raw.items() if key in allowed})


def summarize_replicate_prefix(draws: pd.DataFrame, replicate_count: int) -> pd.DataFrame:
    """Summarize the first N nested, deterministic replicate draws per country-origin-year."""
    if replicate_count < 1:
        raise ValueError("replicate_count must be positive")
    prefix = draws.loc[draws.replicate < replicate_count]
    if prefix.empty:
        raise ValueError(f"No draws found for replicate_count={replicate_count}")
    grouped = prefix.groupby(KEYS, sort=True).tfr
    result = grouped.agg(
        q025=lambda values: values.quantile(0.025),
        q10=lambda values: values.quantile(0.10),
        median="median",
        q90=lambda values: values.quantile(0.90),
        q975=lambda values: values.quantile(0.975),
    ).reset_index()
    result["replicates"] = replicate_count
    return result


def score_predictions(predictions: pd.DataFrame, observed: pd.DataFrame) -> dict:
    frame = predictions.merge(
        observed, on=["iso3", "year"], how="inner", validate="many_to_one"
    )
    if frame.empty:
        raise ValueError("No observed outcomes matched the replicate-sensitivity forecasts")
    actual = frame["tfr"].to_numpy(float)
    central = frame["median"].to_numpy(float)
    q10 = frame["q10"].to_numpy(float)
    q90 = frame["q90"].to_numpy(float)
    q025 = frame["q025"].to_numpy(float)
    q975 = frame["q975"].to_numpy(float)
    return {
        "n_cells": len(frame),
        "n_countries": frame.iso3.nunique(),
        "MAE": mae(actual, central),
        "RMSE": rmse(actual, central),
        "sMAPE_pct": smape(actual, central),
        "bias": float(np.mean(central - actual)),
        "coverage_80_pct": 100.0 * interval_coverage(actual, q10, q90),
        "coverage_95_pct": 100.0 * interval_coverage(actual, q025, q975),
        "winkler_80": interval_score(actual, q10, q90, 0.20),
        "winkler_95": interval_score(actual, q025, q975, 0.05),
        "mean_width_80": float(np.mean(q90 - q10)),
        "mean_width_95": float(np.mean(q975 - q025)),
        "pinball_10": pinball_loss(actual, q10, 0.10),
        "pinball_50": pinball_loss(actual, central, 0.50),
        "pinball_90": pinball_loss(actual, q90, 0.90),
    }


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_draws(
    panel: pd.DataFrame,
    observed: pd.DataFrame,
    countries: list[str],
    origins: list[int],
    horizon: int,
    max_replicates: int,
    config: ABMConfig,
    hfd_parity_dir: Path | None = None,
) -> tuple[pd.DataFrame, dict[str, str]]:
    country_groups = {code: group for code, group in panel.groupby("iso3", sort=True)}
    observed_groups = {code: group for code, group in observed.groupby("iso3", sort=True)}
    missing = sorted(set(countries) - set(country_groups))
    if missing:
        raise ValueError(f"WPP panel lacks selected areas: {', '.join(missing)}")

    rows = []
    calibration_sources: dict[str, str] = {}
    for code in countries:
        country = country_groups[code]
        country_observed = observed_groups.get(code, observed.iloc[0:0])
        for origin in origins:
            target_years = set(range(origin + 1, origin + horizon + 1))
            available = set(
                country_observed.loc[country_observed.tfr.notna(), "year"].astype(int)
            )
            if target_years - available:
                missing_years = sorted(target_years - available)
                raise ValueError(
                    f"{code} origin={origin}: missing observed target years {missing_years}"
                )

            history = country.loc[country.year <= origin]
            at_origin = country.loc[country.year == origin]
            population = at_origin[["age", "female_population_thousands"]]
            mortality = at_origin[["age", "female_qx"]].dropna()
            fertility = history[["year", "age", "asfr_per_woman_year"]]
            if population.empty or mortality.empty or fertility.asfr_per_woman_year.notna().sum() == 0:
                raise ValueError(
                    f"{code} origin={origin}: incomplete WPP population stock, mortality or ASFR"
                )
            fertility, calibration_source = calibrate_asfr_to_observed_tfr(
                fertility, country_observed, origin
            )
            calibration_sources[f"{code}:{origin}"] = calibration_source
            initial_rng = np.random.default_rng(
                _initial_state_seed(config.seed, code, origin)
            )
            initial_parity = load_hfd_parity_distribution_for_run(
                hfd_parity_dir,
                iso3=code,
                origin=origin,
                max_parity=config.max_parity,
            )
            initial_agents = make_initial_agents(
                population, fertility, origin, config, initial_rng,
                initial_parity_distribution=initial_parity,
            )
            parity_metadata = initial_agents.attrs.get(
                "parity_initialization",
                {"source": "poisson_cohort_approximation"},
            )

            for replicate in range(max_replicates):
                seed = _replicate_seed(config.seed, code, origin, replicate)
                result = simulate_replicate(
                    fertility, population, mortality, origin, horizon, config, seed,
                    initial_agents=initial_agents,
                )
                result["iso3"] = code
                result["origin"] = origin
                result["replicate"] = replicate
                result["parity_initialization_source"] = parity_metadata.get(
                    "source", "poisson_cohort_approximation"
                )
                result["parity_reference_year"] = (
                    parity_metadata.get("source_years", [None])[0]
                    if parity_metadata.get("source_years") else None
                )
                result["parity_area_code"] = (
                    parity_metadata.get("area_codes", [None])[0]
                    if parity_metadata.get("area_codes") else None
                )
                rows.append(result[
                    [
                        "iso3", "origin", "replicate", "year", "tfr",
                        "parity_initialization_source", "parity_reference_year",
                        "parity_area_code",
                    ]
                ])
            print(
                f"{code} origin={origin}: {max_replicates} independent replicate streams; "
                f"calibration={calibration_source}; parity={parity_metadata.get('source', 'poisson_cohort_approximation')}"
            )
    return pd.concat(rows, ignore_index=True), calibration_sources


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, default=Path("data/processed/wpp2024_fertility_age.csv.gz"))
    parser.add_argument("--observed", type=Path, default=Path("data/processed/empirical_tfr.csv"))
    parser.add_argument("--config", type=Path, default=Path("configs/abm_priors.json"))
    parser.add_argument("--hfd-parity-dir", type=Path, default=None)
    parser.add_argument("--countries", nargs="+", default=DEFAULT_COUNTRIES)
    parser.add_argument("--origins", nargs="+", type=int, default=DEFAULT_ORIGINS)
    parser.add_argument("--horizon", type=int, default=15)
    parser.add_argument("--replicate-counts", nargs="+", type=int, default=DEFAULT_REPLICATE_COUNTS)
    parser.add_argument("--agents-per-age", type=int, default=32)
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--out-dir", type=Path, default=Path("reports/abm-replicate-sensitivity"))
    args = parser.parse_args()

    counts = args.replicate_counts
    if not counts or counts != sorted(set(counts)) or counts[0] < 2:
        raise SystemExit("--replicate-counts must be unique, increasing integers >= 2")
    if args.horizon < 1 or not args.countries or not args.origins:
        raise SystemExit("countries, origins and a positive horizon are required")

    panel_columns = [
        "iso3", "year", "age", "asfr_per_woman_year",
        "female_population_thousands", "female_qx",
    ]
    panel = pd.read_csv(args.panel, usecols=panel_columns, low_memory=False)
    observed = pd.read_csv(args.observed)
    if "is_observed" in observed:
        observed = observed.loc[
            observed.is_observed.astype(str).str.lower().isin(["true", "1"])
        ]
    observed = observed[["iso3", "year", "tfr"]].copy()
    observed["year"] = pd.to_numeric(observed.year, errors="raise").astype(int)
    observed["tfr"] = pd.to_numeric(observed.tfr, errors="coerce")
    observed = (
        observed.dropna(subset=["tfr"])
        .groupby(["iso3", "year"], as_index=False).tfr.median()
    )

    config = load_config(args.config, args.agents_per_age, args.seed)
    max_replicates = max(counts)
    draws, calibration_sources = build_draws(
        panel, observed, args.countries, args.origins,
        args.horizon, max_replicates, config, args.hfd_parity_dir,
    )

    prediction_frames = [
        summarize_replicate_prefix(draws, count)
        for count in counts
    ]
    predictions = pd.concat(prediction_frames, ignore_index=True)
    score_rows = []
    country_rows = []
    for count in counts:
        frame = predictions.loc[predictions.replicates == count]
        for origin in [None, *args.origins]:
            subset = frame if origin is None else frame.loc[frame.origin == origin]
            if subset.empty:
                continue
            row = score_predictions(subset, observed)
            row.update({
                "replicates": count,
                "origin": "pooled" if origin is None else origin,
            })
            score_rows.append(row)
            if origin is not None:
                for code, country_frame in subset.groupby("iso3"):
                    country_row = score_predictions(country_frame, observed)
                    country_row.update({
                        "replicates": count, "origin": origin, "iso3": code,
                    })
                    country_rows.append(country_row)

    reference = predictions.loc[predictions.replicates == max_replicates, KEYS + QUANTILES]
    stability_rows = []
    for count in counts:
        sample = predictions.loc[predictions.replicates == count]
        joined = sample.merge(
            reference, on=KEYS, how="inner", suffixes=("", "_reference"),
            validate="one_to_one",
        )
        for origin in ["pooled", *args.origins]:
            block = joined if origin == "pooled" else joined.loc[joined.origin == origin]
            row = {
                "replicates": count,
                "origin": origin,
                "n_cells": len(block),
            }
            for column in QUANTILES:
                row[f"mean_abs_{column}_difference_from_{max_replicates}"] = float(
                    np.mean(np.abs(block[column] - block[f"{column}_reference"]))
                )
            stability_rows.append(row)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    scores = pd.DataFrame(score_rows)
    country_scores = pd.DataFrame(country_rows)
    stability = pd.DataFrame(stability_rows)
    scores.to_csv(args.out_dir / "scores_by_replicate_count.csv", index=False)
    country_scores.to_csv(args.out_dir / "country_origin_scores.csv", index=False)
    stability.to_csv(args.out_dir / "quantile_stability_vs_max.csv", index=False)
    predictions.to_csv(args.out_dir / "predictions_by_replicate_count.csv.gz", index=False)
    draws.to_csv(args.out_dir / "replicate_draws.csv.gz", index=False)

    manifest = {
        "initial_state_seed_scheme": "blake2b(base_seed, iso3, origin, initial-state)",
        "event_seed_scheme": "blake2b(base_seed, iso3, origin, replicate)",
        "base_seed": args.seed,
        "agents_per_age": args.agents_per_age,
        "origins": args.origins,
        "horizon": args.horizon,
        "replicate_counts": counts,
        "maximum_nested_replicates": max_replicates,
        "countries": args.countries,
        "calibration_sources": calibration_sources,
        "parity_initialization_by_country_origin": {
            f"{iso3}:{origin}": {
                "source": str(group.parity_initialization_source.iloc[0]),
                "source_year": (
                    None if pd.isna(group.parity_reference_year.iloc[0])
                    else int(group.parity_reference_year.iloc[0])
                ),
                "area_code": (
                    None if pd.isna(group.parity_area_code.iloc[0])
                    else str(group.parity_area_code.iloc[0])
                ),
            }
            for (iso3, origin), group in draws.groupby(["iso3", "origin"], sort=True)
        },
        "parity_fallback_country_origins": sorted(
            key for key, value in {
                f"{iso3}:{origin}": str(group.parity_initialization_source.iloc[0])
                for (iso3, origin), group in draws.groupby(["iso3", "origin"], sort=True)
            }.items() if value != "hfd_input_age_parity"
        ),
        "panel_sha256": file_sha256(args.panel),
        "observed_sha256": file_sha256(args.observed),
        "config_sha256": file_sha256(args.config),
        "selection_note": (
            "Fixed diagnostic sample spanning low-to-high observed fertility levels and "
            "multiple world regions; it is not a probability sample of all WPP territories."
        ),
    }
    (args.out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    lines = [
        "# ABM Monte Carlo replicate-count sensitivity",
        "",
        f"Countries: {', '.join(args.countries)}.",
        f"Forecast origins: {', '.join(map(str, args.origins))}; horizon: {args.horizon} years.",
        f"Representative agents per age: {args.agents_per_age}; nested replicate counts: {', '.join(map(str, counts))}.",
        "",
        "Each country-origin pair uses one fixed, deterministic latent-state population initialization. Independent event streams are derived for each replicate; replicate prefixes are nested: the 10-replicate ensemble is the first 10 draws of the 50/100/250/500 runs, not a separately randomized run.",
        "",
        "## Forecast quality by replicate count",
        "",
        "| Replicates | Origin | Cells | Countries | MAE | RMSE | sMAPE | 80% coverage | 95% coverage | Winkler 80 | Winkler 95 | Mean width 80 | Mean width 95 |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in scores.itertuples(index=False):
        lines.append(
            f"| {row.replicates} | {row.origin} | {row.n_cells} | {row.n_countries} | "
            f"{row.MAE:.4f} | {row.RMSE:.4f} | {row.sMAPE_pct:.2f}% | "
            f"{row.coverage_80_pct:.1f}% | {row.coverage_95_pct:.1f}% | "
            f"{row.winkler_80:.4f} | {row.winkler_95:.4f} | "
            f"{row.mean_width_80:.4f} | {row.mean_width_95:.4f} |"
        )
    lines += [
        "",
        f"## Quantile stability relative to {max_replicates} replicates",
        "",
        "The table reports mean absolute differences in estimated quantiles for the same country-origin-year cells. The maximum-replicate ensemble is a numerical reference, not ground truth.",
        "",
        "| Replicates | Origin | Cells | Δ q2.5% | Δ q10% | Δ median | Δ q90% | Δ q97.5% |",
        "|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in stability.itertuples(index=False):
        lines.append(
            f"| {row.replicates} | {row.origin} | {row.n_cells} | "
            f"{getattr(row, f'mean_abs_q025_difference_from_{max_replicates}'):.5f} | "
            f"{getattr(row, f'mean_abs_q10_difference_from_{max_replicates}'):.5f} | "
            f"{getattr(row, f'mean_abs_median_difference_from_{max_replicates}'):.5f} | "
            f"{getattr(row, f'mean_abs_q90_difference_from_{max_replicates}'):.5f} | "
            f"{getattr(row, f'mean_abs_q975_difference_from_{max_replicates}'):.5f} |"
        )
    lines += [
        "",
        "## Interpretation limits",
        "",
        "This is a fixed 12-country diagnostic sample, not the global 237-area performance benchmark. The sample is deliberately spread across observed fertility levels and regions; its empirical coverage must not be generalized to all countries.",
        "",
        "Increasing replicate count reduces Monte Carlo noise in estimated quantiles. It does not add behavioural-parameter, initial-population, data-vintage, migration or structural uncertainty to the ABM. If 500-replicate intervals remain miscalibrated against the observed outcomes, the remaining error is not explained by finite replicate count alone.",
        "",
        "At 500 draws, the empirical 2.5% tails still contain only about 12–13 draws per side. These results diagnose convergence; they do not establish fully calibrated 95% predictive intervals.",
        "",
        "See manifest.json for source hashes and exact seeds/configuration. Replicate-level TFR draws and prefix summaries are included as compressed CSV files.",
        "",
    ]
    report = "\n".join(lines)
    (args.out_dir / "README.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
