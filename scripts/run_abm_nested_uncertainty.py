#!/usr/bin/env python3
"""Estimate initial-state and event-process uncertainty with nested ABM replicates."""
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
    _nested_process_seed,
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

DEFAULT_COUNTRIES = ["CHN", "IND", "NGA", "RUS", "USA"]
DEFAULT_ORIGINS = [1995, 2000, 2006]
KEYS = ["iso3", "origin", "year"]


def load_config(path: Path, agents_per_age: int, seed: int) -> ABMConfig:
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["agents_per_age"] = agents_per_age
    raw["seed"] = seed
    tuple_fields = {
        "desired_children_probabilities",
        "education_probabilities",
        "income_probabilities",
        "behavior_probabilities",
        "behavior_effects",
    }
    for key in tuple_fields & raw.keys():
        raw[key] = tuple(raw[key])
    allowed = ABMConfig.__dataclass_fields__
    return ABMConfig(**{key: value for key, value in raw.items() if key in allowed})


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare_observed(path: Path) -> pd.DataFrame:
    observed = pd.read_csv(path)
    if "is_observed" in observed:
        observed = observed.loc[
            observed.is_observed.astype(str).str.lower().isin({"true", "1"})
        ]
    observed["year"] = pd.to_numeric(observed.year, errors="raise").astype(int)
    observed["tfr"] = pd.to_numeric(observed.tfr, errors="coerce")
    return (
        observed.dropna(subset=["tfr"])
        .groupby(["iso3", "year"], as_index=False)
        .tfr.median()
    )


def run_nested_draws(
    panel: pd.DataFrame,
    observed: pd.DataFrame,
    countries: list[str],
    origins: list[int],
    horizon: int,
    state_replicates: int,
    process_replicates: int,
    config: ABMConfig,
    hfd_parity_dir: Path | None = None,
) -> tuple[pd.DataFrame, dict[str, str]]:
    """Run process replicates within each independently sampled initial state."""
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
            available = set(country_observed.year.astype(int))
            if target_years - available:
                raise ValueError(
                    f"{code} origin={origin}: missing observed target years "
                    f"{sorted(target_years - available)}"
                )

            history = country.loc[country.year.le(origin)]
            at_origin = country.loc[country.year.eq(origin)]
            population = at_origin[["age", "female_population_thousands"]]
            mortality = at_origin[["age", "female_qx"]].dropna()
            fertility = history[["year", "age", "asfr_per_woman_year"]]
            if (
                population.empty
                or mortality.empty
                or fertility.asfr_per_woman_year.notna().sum() == 0
            ):
                raise ValueError(
                    f"{code} origin={origin}: incomplete WPP population, mortality or ASFR"
                )

            fertility, calibration_source = calibrate_asfr_to_observed_tfr(
                fertility, country_observed, origin
            )
            calibration_sources[f"{code}:{origin}"] = calibration_source

            for state_rep in range(state_replicates):
                state_rng = np.random.default_rng(
                    _initial_state_seed(config.seed, code, origin, state_rep)
                )
                initial_parity = load_hfd_parity_distribution_for_run(
                    hfd_parity_dir,
                    iso3=code,
                    origin=origin,
                    max_parity=config.max_parity,
                )
                initial_agents = make_initial_agents(
                    population, fertility, origin, config, state_rng,
                    initial_parity_distribution=initial_parity,
                )
                parity_metadata = initial_agents.attrs.get(
                    "parity_initialization",
                    {"source": "poisson_cohort_approximation"},
                )

                for process_rep in range(process_replicates):
                    event_seed = _nested_process_seed(
                        config.seed, code, origin, state_rep, process_rep
                    )
                    result = simulate_replicate(
                        fertility,
                        population,
                        mortality,
                        origin,
                        horizon,
                        config,
                        event_seed,
                        initial_agents=initial_agents,
                    )
                    result["iso3"] = code
                    result["origin"] = origin
                    result["state_replicate"] = state_rep
                    result["process_replicate"] = process_rep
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
                            "iso3", "origin", "state_replicate", "process_replicate",
                            "year", "tfr", "births", "female_exposure_15_49",
                            "parity_initialization_source", "parity_reference_year",
                            "parity_area_code",
                        ]
                    ])
            print(
                f"{code} origin={origin}: {state_replicates} initial states x "
                f"{process_replicates} process replicates complete"
            )
    return pd.concat(rows, ignore_index=True), calibration_sources


def summarize_nested_draws(draws: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute full predictive quantiles and law-of-total-variance components."""
    required = {
        *KEYS, "state_replicate", "process_replicate", "tfr",
        "births", "female_exposure_15_49",
    }
    missing = required - set(draws.columns)
    if missing:
        raise ValueError(f"nested draws lack columns: {sorted(missing)}")
    if draws.duplicated([*KEYS, "state_replicate", "process_replicate"]).any():
        raise ValueError("duplicate country/origin/year/state/process draws")

    prediction_rows = []
    component_rows = []
    for key, block in draws.groupby(KEYS, sort=True):
        state_groups = list(block.groupby("state_replicate", sort=True))
        state_means = []
        state_variances = []
        state_widths_80 = []
        state_widths_95 = []
        for _, state_block in state_groups:
            values = state_block.tfr.to_numpy(dtype=float)
            if len(values) < 2:
                raise ValueError("each initial state requires at least two process replicates")
            state_means.append(float(values.mean()))
            state_variances.append(float(values.var(ddof=1)))
            state_widths_80.append(
                float(np.quantile(values, 0.90) - np.quantile(values, 0.10))
            )
            state_widths_95.append(
                float(np.quantile(values, 0.975) - np.quantile(values, 0.025))
            )

        if len(state_means) < 2:
            raise ValueError("at least two initial-state replicates are required")
        process_count = int(block.process_replicate.nunique())
        within_process = float(np.mean(state_variances))
        between_raw = float(np.var(state_means, ddof=1))
        between_mc_corrected = between_raw - within_process / process_count
        between_nonnegative = max(0.0, between_mc_corrected)
        total_component_sum = within_process + between_nonnegative
        values = block.tfr.to_numpy(dtype=float)
        q025, q10, median, q90, q975 = np.quantile(
            values, [0.025, 0.10, 0.50, 0.90, 0.975]
        )

        iso3, origin, year = key
        prediction_rows.append({
            "iso3": iso3,
            "origin": int(origin),
            "year": int(year),
            "state_replicates": len(state_means),
            "process_replicates_per_state": process_count,
            "median": float(median),
            "mean": float(values.mean()),
            "q025": float(q025),
            "q10": float(q10),
            "q90": float(q90),
            "q975": float(q975),
            "mean_process_width_80": float(np.mean(state_widths_80)),
            "mean_process_width_95": float(np.mean(state_widths_95)),
            "total_width_80": float(q90 - q10),
            "total_width_95": float(q975 - q025),
        })
        component_rows.append({
            "iso3": iso3,
            "origin": int(origin),
            "year": int(year),
            "state_replicates": len(state_means),
            "process_replicates_per_state": process_count,
            "within_process_variance": within_process,
            "between_state_variance_raw": between_raw,
            "between_state_variance_mc_corrected": between_mc_corrected,
            "between_state_variance_nonnegative": between_nonnegative,
            "total_variance_component_sum": total_component_sum,
            "pooled_draw_variance": float(values.var(ddof=1)),
            "negative_corrected_between_component": bool(between_mc_corrected < 0),
        })

    return pd.DataFrame(prediction_rows), pd.DataFrame(component_rows)


def evaluate_predictions(
    predictions: pd.DataFrame,
    observed: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    merged = predictions.merge(
        observed, on=["iso3", "year"], how="inner", validate="many_to_one"
    ).dropna(subset=["tfr"])
    if merged.empty:
        raise ValueError("no observed country/origin/year cells overlap nested predictions")

    def score(frame: pd.DataFrame) -> dict[str, float | int]:
        y = frame.tfr.to_numpy(dtype=float)
        median = frame["median"].to_numpy(dtype=float)
        q10 = frame.q10.to_numpy(dtype=float)
        q90 = frame.q90.to_numpy(dtype=float)
        q025 = frame.q025.to_numpy(dtype=float)
        q975 = frame.q975.to_numpy(dtype=float)
        return {
            "n_cells": len(frame),
            "n_countries": frame.iso3.nunique(),
            "MAE": mae(y, median),
            "RMSE": rmse(y, median),
            "sMAPE_pct": smape(y, median),
            "bias": float(np.mean(median - y)),
            "coverage_80_pct": 100.0 * interval_coverage(y, q10, q90),
            "coverage_95_pct": 100.0 * interval_coverage(y, q025, q975),
            "winkler_80": interval_score(y, q10, q90, 0.20),
            "winkler_95": interval_score(y, q025, q975, 0.05),
            "pinball_10": pinball_loss(y, q10, 0.10),
            "pinball_50": pinball_loss(y, median, 0.50),
            "pinball_90": pinball_loss(y, q90, 0.90),
            "mean_process_width_80": float(frame.mean_process_width_80.mean()),
            "mean_total_width_80": float(frame.total_width_80.mean()),
            "mean_process_width_95": float(frame.mean_process_width_95.mean()),
            "mean_total_width_95": float(frame.total_width_95.mean()),
        }

    overall = pd.DataFrame([score(merged)])
    by_origin = pd.DataFrame([
        {"origin": int(origin), **score(block)}
        for origin, block in merged.groupby("origin", sort=True)
    ])
    by_country = pd.DataFrame([
        {"iso3": iso3, **score(block)}
        for iso3, block in merged.groupby("iso3", sort=True)
    ])
    return overall, by_origin, by_country


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, default=Path("data/processed/wpp2024_fertility_age.csv.gz"))
    parser.add_argument("--observed", type=Path, default=Path("data/processed/empirical_tfr.csv"))
    parser.add_argument("--config", type=Path, default=Path("configs/abm_priors.json"))
    parser.add_argument("--hfd-parity-dir", type=Path, default=None)
    parser.add_argument("--countries", nargs="+", default=DEFAULT_COUNTRIES)
    parser.add_argument("--origins", nargs="+", type=int, default=DEFAULT_ORIGINS)
    parser.add_argument("--horizon", type=int, default=15)
    parser.add_argument("--state-replicates", type=int, default=50)
    parser.add_argument("--process-replicates", type=int, default=20)
    parser.add_argument("--prototype-count", type=int, default=32)
    parser.add_argument("--seed", type=int, default=20270101)
    parser.add_argument("--out-dir", type=Path, default=Path("reports/abm-nested-uncertainty"))
    args = parser.parse_args()

    if args.state_replicates < 2 or args.process_replicates < 2:
        parser.error("state and process replicates must both be at least two")
    if args.horizon < 1 or args.prototype_count < 1:
        parser.error("horizon and prototype count must be positive")
    if not args.countries or not args.origins:
        parser.error("at least one country and origin must be selected")

    panel_columns = [
        "iso3", "year", "age", "asfr_per_woman_year",
        "female_population_thousands", "female_qx",
    ]
    panel = pd.read_csv(args.panel, usecols=panel_columns, low_memory=False)
    observed = prepare_observed(args.observed)
    config = load_config(args.config, args.prototype_count, args.seed)
    draws, calibration_sources = run_nested_draws(
        panel,
        observed,
        args.countries,
        args.origins,
        args.horizon,
        args.state_replicates,
        args.process_replicates,
        config,
        args.hfd_parity_dir,
    )
    predictions, components = summarize_nested_draws(draws)
    overall, by_origin, by_country = evaluate_predictions(predictions, observed)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    draws.to_csv(args.out_dir / "nested_draws.csv.gz", index=False)
    predictions.to_csv(args.out_dir / "predictive_quantiles.csv", index=False)
    components.to_csv(args.out_dir / "variance_components.csv", index=False)
    overall.to_csv(args.out_dir / "overall_scores.csv", index=False)
    by_origin.to_csv(args.out_dir / "scores_by_origin.csv", index=False)
    by_country.to_csv(args.out_dir / "scores_by_country.csv", index=False)

    manifest = {
        "seed": args.seed,
        "initial_state_seed_scheme": "blake2b(base,iso3,origin,initial-state[,state-replicate])",
        "process_seed_scheme": "state 0 preserves R0-03 replicate seed; higher states use distinct state/process namespaces",
        "state_replicates": args.state_replicates,
        "process_replicates_per_state": args.process_replicates,
        "prototype_count_per_age": args.prototype_count,
        "countries": args.countries,
        "origins": args.origins,
        "horizon": args.horizon,
        "calibration_sources": calibration_sources,
        "panel_sha256": file_sha256(args.panel),
        "observed_sha256": file_sha256(args.observed),
        "config_sha256": file_sha256(args.config),
        "negative_mc_corrected_between_components": int(
            components.negative_corrected_between_component.sum()
        ),
        "parity_initialization_by_country_origin": {
            f"{iso3}:{origin}": {
                "source": str(block.parity_initialization_source.iloc[0]),
                "source_year": (
                    None if pd.isna(block.parity_reference_year.iloc[0])
                    else int(block.parity_reference_year.iloc[0])
                ),
                "area_code": (
                    None if pd.isna(block.parity_area_code.iloc[0])
                    else str(block.parity_area_code.iloc[0])
                ),
            }
            for (iso3, origin), block in draws.groupby(["iso3", "origin"], sort=True)
        },
        "initial_state_distribution_source": "configs/abm_priors.json synthetic global latent priors and current parity initializer",
        "initial_state_variation_is_empirically_calibrated": False,
        "interpretation": (
            "Within-process variance is the mean conditional process variance across sampled initial states. "
            "Between-state variance is the prior-induced variation in conditional state means, estimated as "
            "the sample variance of state means minus within-process variance divided by the number of process "
            "replicates. It is not an empirically calibrated posterior distribution of the real country's "
            "initial parity/behavioural composition: the current synthetic priors are generic and parity "
            "initialization is still approximate. Negative corrected estimates are retained as diagnostics "
            "and indicate insufficient outer/inner Monte Carlo precision. Total predictive quantiles pool "
            "all nested draws. Behavioural parameter/hyperprior, measurement/data-vintage, migration and "
            "structural uncertainty are not sampled by this experiment."
        ),
    }
    (args.out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    variance_summary = components[
        [
            "within_process_variance",
            "between_state_variance_raw",
            "between_state_variance_mc_corrected",
            "between_state_variance_nonnegative",
            "total_variance_component_sum",
            "pooled_draw_variance",
        ]
    ].mean()
    report = [
        "# ABM nested initial-state/process uncertainty experiment",
        "",
        f"Countries: {', '.join(args.countries)}.",
        f"Origins: {', '.join(map(str, args.origins))}; horizon: {args.horizon} years.",
        f"Initial-state replicates: {args.state_replicates}; process replicates per state: {args.process_replicates}; prototypes per age: {args.prototype_count}.",
        "",
        "Each initial latent-state population is sampled once per country/origin/state-replicate and held fixed across its inner process replicates. The event seed namespace changes across both the state and process indices. State replicate zero preserves the existing R0-03 state and process streams.",
        "",
        "## Predictive scores on the observed cohort",
        "",
        overall.to_string(index=False, float_format=lambda value: f"{value:.4f}"),
        "",
        "## Average variance components",
        "",
        variance_summary.to_frame("mean_variance").to_string(float_format=lambda value: f"{value:.8f}"),
        "",
        "The Monte Carlo noise-corrected between-state component is Var(state means) minus mean(within-state process variance)/process_replicates. It measures variation induced by the current synthetic global priors and parity initializer; it is not an empirically calibrated posterior for a country's true initial composition. Negative corrected estimates are retained and counted in the manifest; they signal inadequate nested Monte Carlo precision rather than meaningful negative biological variance.",
        "",
        "Total predictive quantiles are computed by pooling all state × process draws. The process-only interval width is the average within-state q90−q10/q975−q025 width; total interval width is calculated from the pooled draws.",
        "",
        "This experiment samples only prior-induced initial-state variation and event-process variation under fixed current parameters. Because the latent priors are generic and not calibrated to country-specific microdata, the between-state component is a model sensitivity measure, not validated real-population uncertainty. The experiment does not yet include behavioural parameter/hyperprior uncertainty, data-vintage/measurement, migration or structural uncertainty; see docs/abm_uncertainty_decomposition.md.",
        "",
    ]
    (args.out_dir / "README.md").write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report))


if __name__ == "__main__":
    main()
