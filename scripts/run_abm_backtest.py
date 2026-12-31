#!/usr/bin/env python3
"""Run the fertility ABM reconstruction at the NeuralTFR historical origins."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from fertility_lab.abm import ABMConfig, calibrate_asfr_to_observed_tfr, forecast_countries
from fertility_lab.rfd import load_russia_rfd_asfr


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, default=Path("data/processed/wpp2024_fertility_age.csv.gz"))
    parser.add_argument("--origins", type=int, nargs="+", default=[1995, 2000, 2006])
    parser.add_argument("--countries", nargs="+", default=None, help="ISO3 codes; default is all mapped countries")
    parser.add_argument("--expected-country-count", type=int, default=None,
                        help="fail unless the selected WPP cohort has exactly this many areas")
    parser.add_argument("--observed", type=Path, default=Path("data/processed/empirical_tfr.csv"),
                        help="empirical panel used to calibrate the WPP age schedule")
    parser.add_argument("--horizon", type=int, default=15)
    parser.add_argument("--workers", type=int, default=1,
                        help="parallel country workers; independent seeded runs are reproducible")
    parser.add_argument("--replicates", type=int, default=20)
    parser.add_argument("--agents-per-age", type=int, default=64)
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--config", type=Path, default=Path("configs/abm_priors.json"))
    parser.add_argument("--russia-rfd-asfr", type=Path, default=None,
                        help="optional HSE all-birth Russian ASFR compressed CSV schedule; used only for RUS")
    parser.add_argument("--out", type=Path, default=Path("forecasts/abm_backtest.csv"))
    args = parser.parse_args()

    panel = pd.read_csv(args.panel, low_memory=False)
    observed = pd.read_csv(args.observed, usecols=["iso3", "year", "tfr"])
    raw_config = json.loads(args.config.read_text(encoding="utf-8"))
    raw_config["agents_per_age"] = args.agents_per_age
    raw_config["seed"] = args.seed
    tuple_fields = {"desired_children_probabilities", "education_probabilities", "income_probabilities",
                    "behavior_probabilities", "behavior_effects"}
    for key in tuple_fields & raw_config.keys():
        raw_config[key] = tuple(raw_config[key])
    allowed = ABMConfig.__dataclass_fields__
    config = ABMConfig(**{key: value for key, value in raw_config.items() if key in allowed})

    # Partition once. Re-filtering the full WPP panel for every country-origin
    # pair dominates the full-world backtest runtime.
    country_groups = {code: group for code, group in panel.groupby("iso3", sort=True)}
    observed_groups = {code: group for code, group in observed.groupby("iso3", sort=True)}
    codes = args.countries or sorted(country_groups)
    if args.expected_country_count is not None and len(codes) != args.expected_country_count:
        raise SystemExit(
            f"Expected {args.expected_country_count} WPP areas, found {len(codes)}"
        )
    missing_codes = sorted(set(codes) - set(country_groups))
    if missing_codes:
        raise SystemExit(f"WPP panel is missing requested ISO3 areas: {', '.join(missing_codes)}")

    frames = []
    for origin in args.origins:
        tasks = []
        calibration_sources = {}
        for code in codes:
            country = country_groups[code]
            history = country[country.year <= origin]
            at_origin = country[country.year == origin]
            population = at_origin[["age", "female_population_thousands"]]
            mortality = at_origin[["age", "female_qx"]].dropna()
            fertility = history[["year", "age", "asfr_per_woman_year"]]
            if population.empty or mortality.empty or fertility["asfr_per_woman_year"].notna().sum() == 0:
                raise ValueError(f"{code} origin={origin}: incomplete WPP population stock, mortality or ASFR data")
            if code == "RUS" and args.russia_rfd_asfr is not None:
                fertility = load_russia_rfd_asfr(args.russia_rfd_asfr, origin)
                calibration_source = "hse_rfd_asfr_all_births"
            else:
                country_observed = observed_groups.get(code, observed.iloc[0:0])
                fertility, calibration_source = calibrate_asfr_to_observed_tfr(
                    fertility, country_observed, origin
                )
            loc_id = int(country.loc_id.dropna().iloc[0])
            tasks.append((code, (
                fertility, population, mortality, origin, args.horizon,
                args.replicates, config, code, loc_id
            )))
            calibration_sources[code] = calibration_source

        for code, forecast in forecast_countries(tasks, workers=args.workers):
            forecast["tfr_calibration_source"] = calibration_sources[code]
            frames.append(forecast)
            print(f"{code} origin={origin}: {len(forecast)} years; "
                  f"calibration={calibration_sources[code]}")

    result = pd.concat(frames, ignore_index=True)
    for origin in args.origins:
        produced = set(result.loc[result.origin == origin, "iso3"])
        if produced != set(codes):
            missing = sorted(set(codes) - produced)
            raise RuntimeError(f"ABM omitted selected areas at origin {origin}: {missing}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.out, index=False)
    fallback = sorted(result.loc[result.tfr_calibration_source == "wpp_asfr_fallback", "iso3"].unique())
    print(
        f"Wrote {len(result):,} rows for {result.iso3.nunique():,} WPP areas; "
        f"WPP-ASFR fallback areas: {len(fallback)} ({', '.join(fallback) or 'none'})"
    )


if __name__ == "__main__":
    main()
