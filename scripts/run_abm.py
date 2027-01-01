#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from fertility_lab.abm import ABMConfig, forecast_country, scale_asfr_to_observed_tfr
from fertility_lab.hfd_parity import load_hfd_parity_distribution_for_run


def main():
    parser = argparse.ArgumentParser(description="Run the compressed person-state fertility forecasting model.")
    parser.add_argument("--panel", type=Path, required=True)
    parser.add_argument("--country", required=True, help="ISO3 country/area code")
    parser.add_argument("--observed", type=Path, default=Path("data/processed/empirical_tfr.csv"),
                        help="empirical panel used to calibrate the WPP age schedule")
    parser.add_argument("--origin", type=int, default=2023)
    parser.add_argument("--horizon", type=int, default=77)
    parser.add_argument("--replicates", type=int, default=20)
    parser.add_argument("--agents-per-age", type=int, default=64)
    parser.add_argument("--mortality-mode", choices=["hold-origin", "wpp-medium"], default="hold-origin",
                        help="hold-origin is leakage-safe; wpp-medium uses future UN mortality scenario")
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--config", type=Path, default=Path("configs/abm_priors.json"))
    parser.add_argument("--hfd-parity-dir", type=Path, default=None,
                        help="optional local-only HFD distributions named ISO3_origin-YEAR_parity.csv")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    panel = pd.read_csv(args.panel)
    observed = pd.read_csv(args.observed, usecols=["iso3", "year", "tfr"])
    country = panel[panel.iso3 == args.country].copy()
    if country.empty:
        raise SystemExit(f"No WPP rows for ISO3={args.country}")
    historical = country[country.year <= args.origin]
    fertility = historical[["year", "age", "asfr_per_woman_year"]]
    country_observed = observed[observed.iso3 == args.country]
    if country_observed[country_observed.year <= args.origin].empty:
        raise SystemExit(f"No empirical TFR observations for {args.country} through {args.origin}")
    fertility = scale_asfr_to_observed_tfr(fertility, country_observed, args.origin)
    population = country[country.year == args.origin][["age", "female_population_thousands"]]
    mortality = country[country.year == args.origin][["age", "female_qx"]].dropna()
    if population.empty or mortality.empty:
        raise SystemExit(f"Need female population stock and female qx data for {args.country} in {args.origin}")
    raw_config = json.loads(args.config.read_text(encoding="utf-8"))
    raw_config["agents_per_age"] = args.agents_per_age
    raw_config["seed"] = args.seed
    tuple_fields = {"desired_children_probabilities", "education_probabilities", "income_probabilities",
                    "behavior_probabilities", "behavior_effects"}
    for key in tuple_fields & raw_config.keys():
        raw_config[key] = tuple(raw_config[key])
    allowed = ABMConfig.__dataclass_fields__
    config = ABMConfig(**{key: value for key, value in raw_config.items() if key in allowed})
    loc_id = int(country.loc_id.dropna().iloc[0])
    initial_parity = load_hfd_parity_distribution_for_run(
        args.hfd_parity_dir,
        iso3=args.country,
        origin=args.origin,
        max_parity=config.max_parity,
    )
    mortality_projection = None
    if args.mortality_mode == "wpp-medium":
        mortality_projection = country[country.year > args.origin][["year", "age", "female_qx"]].dropna()
        if mortality_projection.empty:
            raise SystemExit("WPP medium future mortality was requested but no future qx rows are available")
    forecasts = forecast_country(
        fertility_history=fertility,
        population_at_origin=population, mortality_at_origin=mortality,
        origin=args.origin, horizon=args.horizon, replicates=args.replicates,
        config=config, iso3=args.country, loc_id=loc_id,
        mortality_projection=mortality_projection,
        initial_parity_distribution=initial_parity,
    )
    parity_metadata = forecasts.attrs.get(
        "parity_initialization",
        {"source": "poisson_cohort_approximation"},
    )
    forecasts["parity_initialization_source"] = parity_metadata.get(
        "source", "poisson_cohort_approximation"
    )
    forecasts["parity_reference_year"] = (
        parity_metadata.get("source_years", [None])[0]
        if parity_metadata.get("source_years") else None
    )
    forecasts["parity_area_code"] = (
        parity_metadata.get("area_codes", [None])[0]
        if parity_metadata.get("area_codes") else None
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    forecasts.to_csv(args.out, index=False)
    manifest_path = args.out.with_suffix(".manifest.json")
    manifest = {
        "model": "ABM-reconstruction",
        "iso3": args.country,
        "origin": args.origin,
        "horizon_years": args.horizon,
        "event_semantics": "person-count",
        "initial_state_policy": "fixed-country-origin",
        "prototype_count_per_age": config.agents_per_age,
        "process_replicates": args.replicates,
        "seed": config.seed,
        "mortality_mode": args.mortality_mode,
        "parity_initialization": parity_metadata,
        "hfd_input_release_policy": (
            "HFD inputs remain local-only; only source hashes and derived metadata are written."
        ),
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"Wrote {len(forecasts)} annual forecasts to {args.out}; "
        f"parity initialization={parity_metadata.get('source', 'poisson_cohort_approximation')}"
    )


if __name__ == "__main__":
    main()
