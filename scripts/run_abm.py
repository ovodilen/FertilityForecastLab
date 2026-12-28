#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from fertility_lab.abm import ABMConfig, forecast_country


def main():
    parser = argparse.ArgumentParser(description="Run the reconstructed weighted-agent TFR model.")
    parser.add_argument("--panel", type=Path, required=True)
    parser.add_argument("--country", required=True, help="ISO3 country/area code")
    parser.add_argument("--origin", type=int, default=2023)
    parser.add_argument("--horizon", type=int, default=77)
    parser.add_argument("--replicates", type=int, default=20)
    parser.add_argument("--agents-per-age", type=int, default=64)
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--config", type=Path, default=Path("configs/abm_priors.json"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    panel = pd.read_csv(args.panel)
    country = panel[panel.iso3 == args.country].copy()
    if country.empty:
        raise SystemExit(f"No WPP rows for ISO3={args.country}")
    historical = country[country.year <= args.origin]
    population = country[country.year == args.origin][["age", "female_exposure_thousands"]]
    mortality = country[country.year == args.origin][["age", "female_qx"]].dropna()
    if population.empty or mortality.empty:
        raise SystemExit(f"Need exposure and female qx data for {args.country} in {args.origin}")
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
    forecasts = forecast_country(
        fertility_history=historical[["year", "age", "asfr_per_woman_year"]],
        population_at_origin=population, mortality_at_origin=mortality,
        origin=args.origin, horizon=args.horizon, replicates=args.replicates,
        config=config, iso3=args.country, loc_id=loc_id,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    forecasts.to_csv(args.out, index=False)
    print(f"Wrote {len(forecasts)} annual forecasts to {args.out}")


if __name__ == "__main__":
    main()
