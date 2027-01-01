#!/usr/bin/env python3
"""Measure ABM sensitivity to latent-state prototype resolution."""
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
    observed = observed[["iso3", "year", "tfr"]].copy()
    observed["year"] = pd.to_numeric(observed.year, errors="raise").astype(int)
    observed["tfr"] = pd.to_numeric(observed.tfr, errors="coerce")
    return (
        observed.dropna(subset=["tfr"])
        .groupby(["iso3", "year"], as_index=False).tfr.median()
    )


def run_prototype_draws(
    panel: pd.DataFrame,
    observed: pd.DataFrame,
    countries: list[str],
    origins: list[int],
    horizon: int,
    replicates: int,
    prototype_counts: list[int],
    config_path: Path,
    seed: int,
    hfd_parity_dir: Path | None = None,
) -> tuple[pd.DataFrame, dict[str, str]]:
    country_groups = {code: group for code, group in panel.groupby("iso3", sort=True)}
    observed_groups = {code: group for code, group in observed.groupby("iso3", sort=True)}
    missing = sorted(set(countries) - set(country_groups))
    if missing:
        raise ValueError(f"WPP panel lacks selected areas: {', '.join(missing)}")

    rows = []
    calibration_sources: dict[str, str] = {}
    for prototype_count in prototype_counts:
        config = load_config(config_path, prototype_count, seed)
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
                calibration_sources[f"{prototype_count}:{code}:{origin}"] = calibration_source

                initial_rng = np.random.default_rng(
                    _initial_state_seed(seed, code, origin)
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

                for replicate in range(replicates):
                    event_seed = _replicate_seed(seed, code, origin, replicate)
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
                    result["prototype_count"] = prototype_count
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
                            "prototype_count", "iso3", "origin", "replicate", "year", "tfr",
                            "parity_initialization_source", "parity_reference_year", "parity_area_code",
                        ]
                    ])
            print(
                f"prototype_count={prototype_count} {code}: completed {len(origins)} origins"
            )
    return pd.concat(rows, ignore_index=True), calibration_sources


def summarize_predictions(draws: pd.DataFrame) -> pd.DataFrame:
    """Summarize process replicates for each prototype/country/origin/year."""
    required = {"prototype_count", *KEYS, "replicate", "tfr"}
    missing = required - set(draws.columns)
    if missing:
        raise ValueError(f"replicate draws lack columns: {sorted(missing)}")
    if draws.duplicated(["prototype_count", *KEYS, "replicate"]).any():
        raise ValueError("duplicate prototype/country/origin/year/replicate draws")
    result = (
        draws.groupby(["prototype_count", *KEYS], sort=True).tfr
        .agg(
            q025=lambda values: values.quantile(0.025),
            q10=lambda values: values.quantile(0.10),
            median="median",
            q90=lambda values: values.quantile(0.90),
            q975=lambda values: values.quantile(0.975),
            replicate_count="size",
        )
        .reset_index()
    )
    if not (result.q025 <= result.q10).all() or not (result.q10 <= result["median"]).all():
        raise AssertionError("lower prototype-sensitivity quantiles crossed")
    if not (result["median"] <= result.q90).all() or not (result.q90 <= result.q975).all():
        raise AssertionError("upper prototype-sensitivity quantiles crossed")
    return result


def _score(frame: pd.DataFrame) -> dict[str, float | int]:
    y = frame.tfr.to_numpy(float)
    median = frame["median"].to_numpy(float)
    q10 = frame.q10.to_numpy(float)
    q90 = frame.q90.to_numpy(float)
    q025 = frame.q025.to_numpy(float)
    q975 = frame.q975.to_numpy(float)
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
        "mean_width_80": float(np.mean(q90 - q10)),
        "mean_width_95": float(np.mean(q975 - q025)),
        "pinball_10": pinball_loss(y, q10, 0.10),
        "pinball_50": pinball_loss(y, median, 0.50),
        "pinball_90": pinball_loss(y, q90, 0.90),
    }


def evaluate_prototypes(
    predictions: pd.DataFrame,
    observed: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    """Score only the exact country/origin/year intersection across all resolutions."""
    merged = predictions.merge(
        observed, on=["iso3", "year"], how="inner", validate="many_to_one"
    ).dropna(subset=["tfr", *QUANTILES])
    key_sets = {
        count: set(map(tuple, frame[KEYS].itertuples(index=False, name=None)))
        for count, frame in merged.groupby("prototype_count")
    }
    common = set.intersection(*key_sets.values()) if key_sets else set()
    if not common:
        raise ValueError("no common observed forecast cells across prototype counts")
    common_index = pd.MultiIndex.from_tuples(sorted(common), names=KEYS)
    common_frame = merged.set_index(KEYS).loc[common_index].reset_index()

    score_rows = []
    origin_rows = []
    country_rows = []
    for prototype_count, block in common_frame.groupby("prototype_count", sort=True):
        score_rows.append({
            "prototype_count": int(prototype_count),
            **_score(block),
        })
        for origin, origin_block in block.groupby("origin", sort=True):
            origin_rows.append({
                "prototype_count": int(prototype_count),
                "origin": int(origin),
                **_score(origin_block),
            })
        for (origin, iso3), country_block in block.groupby(["origin", "iso3"], sort=True):
            country_rows.append({
                "prototype_count": int(prototype_count),
                "origin": int(origin),
                "iso3": iso3,
                **_score(country_block),
            })

    reference_count = int(common_frame.prototype_count.max())
    reference = common_frame.loc[
        common_frame.prototype_count.eq(reference_count),
        [*KEYS, *QUANTILES],
    ].rename(columns={column: f"{column}_reference" for column in QUANTILES})
    stability_rows = []
    for prototype_count, block in common_frame.groupby("prototype_count", sort=True):
        paired = block.merge(reference, on=KEYS, validate="one_to_one")
        row = {
            "prototype_count": int(prototype_count),
            "reference_prototype_count": reference_count,
            "n_cells": len(paired),
            "n_countries": paired.iso3.nunique(),
        }
        for column in QUANTILES:
            row[f"mean_abs_{column}_difference"] = float(
                np.abs(paired[column] - paired[f"{column}_reference"]).mean()
            )
        stability_rows.append(row)

    coverage = {
        "common_cells": int(len(common_frame[KEYS].drop_duplicates())),
        "common_countries": sorted(common_frame.iso3.unique().tolist()),
        "origins": sorted(common_frame.origin.unique().astype(int).tolist()),
        "prototype_counts": sorted(common_frame.prototype_count.unique().astype(int).tolist()),
        "reference_prototype_count": reference_count,
    }
    return (
        pd.DataFrame(score_rows),
        pd.DataFrame(origin_rows),
        pd.DataFrame(country_rows),
        pd.DataFrame(stability_rows),
        coverage,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, default=Path("data/processed/wpp2024_fertility_age.csv.gz"))
    parser.add_argument("--observed", type=Path, default=Path("data/processed/empirical_tfr.csv"))
    parser.add_argument("--config", type=Path, default=Path("configs/abm_priors.json"))
    parser.add_argument("--hfd-parity-dir", type=Path, default=None)
    parser.add_argument("--countries", nargs="+", default=DEFAULT_COUNTRIES)
    parser.add_argument("--origins", nargs="+", type=int, default=DEFAULT_ORIGINS)
    parser.add_argument("--horizon", type=int, default=15)
    parser.add_argument("--replicates", type=int, default=100)
    parser.add_argument("--prototype-counts", nargs="+", type=int, default=[8, 16, 32, 64, 128])
    parser.add_argument("--seed", type=int, default=20270101)
    parser.add_argument("--out-dir", type=Path, default=Path("reports/abm-prototype-sensitivity"))
    args = parser.parse_args()

    counts = args.prototype_counts
    if not counts or counts != sorted(set(counts)) or counts[0] < 1:
        raise SystemExit("--prototype-counts must be unique, increasing positive integers")
    if args.replicates < 2 or args.horizon < 1 or not args.countries or not args.origins:
        raise SystemExit("positive countries/origins/horizon and at least two replicates are required")

    panel_columns = [
        "iso3", "year", "age", "asfr_per_woman_year",
        "female_population_thousands", "female_qx",
    ]
    panel = pd.read_csv(args.panel, usecols=panel_columns, low_memory=False)
    observed = prepare_observed(args.observed)
    draws, calibration_sources = run_prototype_draws(
        panel,
        observed,
        args.countries,
        args.origins,
        args.horizon,
        args.replicates,
        counts,
        args.config,
        args.seed,
        args.hfd_parity_dir,
    )
    predictions = summarize_predictions(draws)
    scores, by_origin, by_country, stability, coverage = evaluate_prototypes(
        predictions, observed
    )

    args.out_dir.mkdir(parents=True, exist_ok=True)
    draws.to_csv(args.out_dir / "replicate_draws.csv.gz", index=False)
    predictions.to_csv(args.out_dir / "predictions_by_prototype.csv.gz", index=False)
    scores.to_csv(args.out_dir / "scores_by_prototype.csv", index=False)
    by_origin.to_csv(args.out_dir / "scores_by_origin.csv", index=False)
    by_country.to_csv(args.out_dir / "country_scores.csv", index=False)
    stability.to_csv(args.out_dir / "quantile_stability_vs_max.csv", index=False)

    manifest = {
        "seed": args.seed,
        "initial_state_seed_scheme": "blake2b(base_seed, iso3, origin, initial-state)",
        "event_seed_scheme": "blake2b(base_seed, iso3, origin, replicate)",
        "latent_state_held_fixed_across_event_replicates": True,
        "replicates_per_prototype_count": args.replicates,
        "prototype_counts": counts,
        "countries_requested": args.countries,
        "origins": args.origins,
        "horizon": args.horizon,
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
        **coverage,
        "interpretation_note": (
            "Intervals are conditional on one sampled latent-state population per country-origin. "
            "They measure process variation, not uncertainty in the latent-state composition or priors. "
            "At 100 replicates, extreme 2.5% tails remain noisy."
        ),
    }
    (args.out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    report = [
        "# ABM latent-state prototype-resolution sensitivity",
        "",
        f"Countries: {', '.join(args.countries)}.",
        f"Origins: {', '.join(map(str, args.origins))}; horizon: {args.horizon} years.",
        f"Prototype counts: {', '.join(map(str, counts))}; event replicates per country-origin-resolution: {args.replicates}.",
        "",
        "Each country-origin-resolution uses one fixed latent-state population, sampled with a dedicated deterministic seed. Event replicates use independent country-origin-replicate streams. Thus interval widths are conditional on the sampled latent-state population; uncertainty in that population's latent composition is not included.",
        "",
        "## Pooled scores on the exact common cohort",
        "",
        scores.to_string(index=False, float_format=lambda value: f"{value:.4f}"),
        "",
        "## Quantile stability relative to the highest prototype count",
        "",
        stability.to_string(index=False, float_format=lambda value: f"{value:.5f}"),
        "",
        "## Interpretation",
        "",
        "This is a fixed diagnostic country sample, not the global 237-area performance benchmark. Scores and coverage are reported on the exact same observed country-origin-year cells across all prototype resolutions.",
        "",
        "Prototype count controls the numerical approximation of latent-state composition. It should not control the number of people exposed to stochastic birth/death events. Stability of point forecasts and quantiles across prototype counts is an acceptance diagnostic, not proof of global accuracy.",
        "",
        f"With {args.replicates} event replicates, the 2.5%/97.5% empirical quantiles use very few tail draws; interpret 95% coverage and tail stability cautiously.",
        "",
        "Initial-state, prior, parameter, data-vintage, migration and structural uncertainty remain separate model limitations.",
        "",
    ]
    (args.out_dir / "README.md").write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report))


if __name__ == "__main__":
    main()
