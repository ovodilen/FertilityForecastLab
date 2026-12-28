#!/usr/bin/env python3
"""Run the fertility ABM reconstruction at the NeuralTFR historical origins."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from fertility_lab.abm import ABMConfig, forecast_country, scale_asfr_to_observed_tfr


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, default=Path("data/processed/wpp2024_fertility_age.csv.gz"))
    parser.add_argument("--origins", type=int, nargs="+", default=[1995, 2000, 2006])
    parser.add_argument("--countries", nargs="+", default=None, help="ISO3 codes; default is all mapped countries")
    parser.add_argument("--observed", type=Path, default=Path("data/processed/empirical_tfr.csv"),
                        help="empirical panel used to calibrate the WPP age schedule")
    parser.add_argument("--horizon", type=int, default=15)
    parser.add_argument("--replicates", type=int, default=20)
    parser.add_argument("--agents-per-age", type=int, default=64)
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--config", type=Path, default=Path("configs/abm_priors.json"))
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
    # Partition once. Re-filtering the full 3.6M-row WPP panel for every
    # (origin, country) pair dominates the full-world backtest runtime.
    country_groups = {code: group for code, group in panel.groupby("iso3", sort=True)}
    observed_groups = {code: group for code, group in observed.groupby("iso3", sort=True)}
    codes = args.countries or sorted(country_groups)
    frames = []
    for origin in args.origins:
        for code in codes:
            country = country_groups.get(code)
            if country is None:
                continue
            history = country[country.year <= origin]
            at_origin = country[country.year == origin]
            population = at_origin[["age", "female_exposure_thousands"]]
            mortality = at_origin[["age", "female_qx"]].dropna()
            fertility = history[["year", "age", "asfr_per_woman_year"]]
            country_observed = observed_groups.get(code, observed.iloc[0:0])
            if population.empty or mortality.empty or fertility["asfr_per_woman_year"].notna().sum() == 0:
                continue
            if country_observed[country_observed.year <= origin].empty:
                print(f"skip {code} origin={origin}: no empirical TFR through origin")
                continue
            fertility = scale_asfr_to_observed_tfr(fertility, country_observed, origin)
            loc_id = int(country.loc_id.dropna().iloc[0])
            forecast = forecast_country(fertility, population, mortality, origin, args.horizon,
                                        args.replicates, config, code, loc_id)
            frames.append(forecast)
            print(f"{code} origin={origin}: {len(forecast)} years")
    if not frames:
        raise SystemExit("No country-origin pairs had sufficient WPP exposure, mortality and ASFR data")
    result = pd.concat(frames, ignore_index=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.out, index=False)
    print(f"Wrote {len(result):,} rows to {args.out}")


if __name__ == "__main__":
    main()
