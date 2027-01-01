#!/usr/bin/env python3
"""Run the 2023–2100 ABM medium-mortality scenario for all WPP territories."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from fertility_lab.abm import ABMConfig, calibrate_asfr_to_observed_tfr, forecast_countries
from fertility_lab.rfd import load_russia_rfd_asfr
from fertility_lab.hfd_parity import load_hfd_parity_distribution_for_run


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


def run_scenarios(
    panel: pd.DataFrame,
    observed: pd.DataFrame,
    countries: list[str] | None,
    origin: int,
    horizon: int,
    replicates: int,
    agents_per_age: int,
    seed: int,
    config_path: Path,
    russia_rfd_asfr: Path | None = None,
    workers: int = 1,
    hfd_parity_dir: Path | None = None,
) -> pd.DataFrame:
    config = load_config(config_path, agents_per_age, seed)
    country_groups = {code: group for code, group in panel.groupby("iso3", sort=True)}
    observed_groups = {code: group for code, group in observed.groupby("iso3", sort=True)}
    codes = countries or sorted(country_groups)
    missing_codes = sorted(set(codes) - set(country_groups))
    if missing_codes:
        raise ValueError(f"WPP panel lacks requested ISO3 areas: {', '.join(missing_codes)}")

    tasks = []
    calibration_sources = {}
    parity_initialization_manifest = {}
    for code in codes:
        country = country_groups[code]
        historical = country[country.year <= origin]
        population = country[country.year == origin][["age", "female_population_thousands"]]
        mortality = country[country.year == origin][["age", "female_qx"]].dropna()
        future_mortality = country[country.year > origin][["year", "age", "female_qx"]].dropna()
        fertility = historical[["year", "age", "asfr_per_woman_year"]]
        if population.empty or mortality.empty or future_mortality.empty:
            raise ValueError(f"{code}: WPP population stock/mortality data are incomplete at origin {origin}")
        if fertility["asfr_per_woman_year"].notna().sum() == 0:
            raise ValueError(f"{code}: WPP ASFR history is unavailable through {origin}")
        if code == "RUS" and russia_rfd_asfr is not None:
            fertility = load_russia_rfd_asfr(russia_rfd_asfr, origin)
            calibration_source = "hse_rfd_asfr_all_births"
        else:
            observed_country = observed_groups.get(code, observed.iloc[0:0])
            fertility, calibration_source = calibrate_asfr_to_observed_tfr(
                fertility, observed_country, origin
            )
        loc_id = int(country.loc_id.dropna().iloc[0])
        initial_parity = load_hfd_parity_distribution_for_run(
            hfd_parity_dir,
            iso3=code,
            origin=origin,
            max_parity=config.max_parity,
        )
        tasks.append((code, (
            fertility, population, mortality, origin, horizon, replicates,
            config, code, loc_id, future_mortality, initial_parity
        )))
        calibration_sources[code] = calibration_source

    outputs = []
    for code, result in forecast_countries(tasks, workers=workers):
        result["tfr_calibration_source"] = calibration_sources[code]
        parity_meta = result.attrs.get(
            "parity_initialization",
            {"source": "poisson_cohort_approximation"},
        )
        parity_initialization_manifest[code] = parity_meta
        result["parity_initialization_source"] = parity_meta.get(
            "source", "poisson_cohort_approximation"
        )
        result["parity_reference_year"] = (
            parity_meta.get("source_years", [None])[0]
            if parity_meta.get("source_years") else None
        )
        result["parity_area_code"] = (
            parity_meta.get("area_codes", [None])[0]
            if parity_meta.get("area_codes") else None
        )
        outputs.append(result)
        print(
            f"{code}: {len(result)} years, {replicates} replicates, "
            f"{agents_per_age} prototypes per age, calibration={calibration_sources[code]}, "
            f"parity={parity_meta.get('source', 'poisson_cohort_approximation')}"
        )
    if not outputs:
        raise ValueError("No country scenarios were run")
    result = pd.concat(outputs, ignore_index=True)
    result.attrs["parity_initialization_by_country"] = parity_initialization_manifest
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, default=Path("data/processed/wpp2024_fertility_age.csv.gz"))
    parser.add_argument("--observed", type=Path, default=Path("data/processed/empirical_tfr.csv"))
    parser.add_argument("--countries", nargs="+", default=None,
                        help="ISO3 codes; default is every mapped WPP territory")
    parser.add_argument("--expected-country-count", type=int, default=None,
                        help="fail unless the WPP panel contains this many selected areas")
    parser.add_argument("--origin", type=int, default=2023)
    parser.add_argument("--horizon", type=int, default=77)
    parser.add_argument("--replicates", type=int, default=20)
    parser.add_argument("--workers", type=int, default=1,
                        help="parallel country workers; independent seeded runs are reproducible")
    parser.add_argument("--agents-per-age", type=int, default=32)
    parser.add_argument("--seed", type=int, default=20261229)
    parser.add_argument("--mortality-mode", choices=["wpp-medium"], default="wpp-medium",
                        help="long-run scenario mortality schedule from WPP2024 Medium")
    parser.add_argument("--config", type=Path, default=Path("configs/abm_priors.json"))
    parser.add_argument("--hfd-parity-dir", type=Path, default=None,
                        help="optional local-only HFD parity distributions named ISO3_origin-YEAR_parity.csv")
    parser.add_argument("--russia-rfd-asfr", type=Path, default=None,
                        help="optional HSE all-birth Russian ASFR compressed CSV schedule; used only for RUS")
    parser.add_argument("--out", type=Path, default=Path("forecasts/longrun/abm_2023.csv"))
    args = parser.parse_args()

    panel = pd.read_csv(args.panel, low_memory=False)
    observed = pd.read_csv(args.observed, usecols=["iso3", "year", "tfr"])
    panel_codes = sorted(panel.iso3.dropna().unique())
    countries = args.countries or panel_codes
    if args.expected_country_count is not None and len(countries) != args.expected_country_count:
        raise SystemExit(
            f"Expected {args.expected_country_count} selected WPP areas, found {len(countries)}"
        )
    result = run_scenarios(
        panel, observed, countries, args.origin, args.horizon,
        args.replicates, args.agents_per_age, args.seed, args.config, args.russia_rfd_asfr,
        args.workers, args.hfd_parity_dir,
    )
    if set(result.iso3.unique()) != set(countries):
        missing = sorted(set(countries) - set(result.iso3.unique()))
        raise RuntimeError(f"ABM scenario omitted selected WPP areas: {missing}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.out, index=False)
    parity_manifest = {
        str(code): {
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
        for code, group in result.groupby("iso3", sort=True)
    }
    full_parity_metadata = result.attrs.get("parity_initialization_by_country", {})
    for code, metadata in full_parity_metadata.items():
        parity_manifest.setdefault(str(code), {}).update(metadata)
    manifest_path = args.out.with_suffix(".manifest.json")
    manifest = {
        "model": "ABM-reconstruction",
        "event_semantics": "person-count",
        "initial_state_policy": "fixed-country-origin",
        "prototype_count_per_age": args.agents_per_age,
        "process_replicates_per_country_origin": args.replicates,
        "seed": args.seed,
        "origin": args.origin,
        "horizon_years": args.horizon,
        "countries": countries,
        "fertility_calibration_sources": {
            str(code): str(group.tfr_calibration_source.iloc[0])
            for code, group in result.groupby("iso3", sort=True)
        },
        "parity_initialization_by_country": parity_manifest,
        "parity_fallback_countries": sorted(
            code for code, metadata in parity_manifest.items()
            if metadata["source"] != "hfd_input_age_parity"
        ),
        "hfd_input_release_policy": (
            "HFD input data remain local-only; only source-file hashes and derived "
            "initialization metadata are recorded in the source distribution manifest."
        ),
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    fallback = sorted(result.loc[result.tfr_calibration_source == "wpp_asfr_fallback", "iso3"].unique())
    parity_fallback = manifest["parity_fallback_countries"]
    print(
        f"Wrote {len(result):,} forecast rows for {result.iso3.nunique():,} WPP areas; "
        f"WPP-ASFR fallback areas: {len(fallback)} ({', '.join(fallback) or 'none'}); "
        f"Poisson parity fallback areas: {len(parity_fallback)}; manifest: {manifest_path}"
    )


if __name__ == "__main__":
    main()
