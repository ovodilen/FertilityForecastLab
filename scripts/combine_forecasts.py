#!/usr/bin/env python3
"""Combine ABM, NeuralTFR, BayesTFR and IHME GBD forecasts."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

COLUMNS = [
    "model", "iso3", "loc_id", "origin", "year",
    "q025", "q10", "median", "q90", "q975",
]
KEYS = ["model", "iso3", "origin", "year"]
MODELS = {"ABM", "NeuralTFR", "BayesTFR", "IHME GBD 2021"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--abm", type=Path, default=Path("forecasts/abm_backtest.csv"))
    parser.add_argument("--neural", type=Path, default=Path("forecasts/neuraltfr_backtest.csv"))
    parser.add_argument("--bayes", type=Path, default=Path("forecasts/bayestfr_backtest.csv"))
    parser.add_argument("--ihme", type=Path, default=Path("forecasts/ihme_gbd2021.csv"))
    parser.add_argument("--out", type=Path, default=Path("forecasts/all_models.csv"))
    args = parser.parse_args()

    frames = [pd.read_csv(path) for path in (args.abm, args.neural, args.bayes, args.ihme)]
    data = pd.concat(frames, ignore_index=True)
    missing = set(COLUMNS) - set(data.columns)
    if missing:
        raise SystemExit(f"Forecast exports lack required columns: {sorted(missing)}")
    if set(data["model"].dropna().unique()) != MODELS:
        raise SystemExit(
            f"Expected exactly the four models {sorted(MODELS)}; "
            f"found {sorted(data['model'].dropna().unique())}"
        )
    if data.duplicated(KEYS).any():
        duplicates = data.loc[data.duplicated(KEYS, keep=False), KEYS].head(10)
        raise SystemExit(f"Duplicate forecast keys detected:\n{duplicates.to_string(index=False)}")

    ihme = data["model"] == "IHME GBD 2021"
    if data.loc[ihme, ["q025", "median", "q975"]].isna().any().any():
        raise SystemExit("IHME GBD forecasts require lower, central and upper 95% values")
    if data.loc[ihme, ["q10", "q90"]].notna().any().any():
        raise SystemExit("IHME GBD supplies 95% intervals only; q10/q90 must remain empty")
    non_ihme = ~ihme
    if data.loc[non_ihme, ["q025", "q10", "median", "q90", "q975"]].isna().any().any():
        raise SystemExit("ABM, NeuralTFR and BayesTFR forecasts must contain all five quantiles")

    data = data[COLUMNS].sort_values(["year", "iso3", "model"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    data.to_csv(args.out, index=False)
    print(
        data.groupby(["model", "origin"])
        .agg(rows=("year", "size"), countries=("iso3", "nunique"))
        .to_string()
    )


if __name__ == "__main__":
    main()
