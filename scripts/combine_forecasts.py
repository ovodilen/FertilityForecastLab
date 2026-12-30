#!/usr/bin/env python3
"""Combine ABM, NeuralTFR, pooled spline QR, BayesTFR and optional IHME GBD forecasts."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

COLUMNS = [
    "model", "iso3", "loc_id", "origin", "year",
    "q025", "q10", "median", "q90", "q975",
]
KEYS = ["model", "iso3", "origin", "year"]
BASE_MODELS = {"ABM-reconstruction", "NeuralTFR", "BayesTFR"}
IHME_MODEL = "IHME GBD 2021"
SPLINE_MODEL = "PooledSplineQR"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--abm", type=Path, default=Path("forecasts/abm_backtest.csv"))
    parser.add_argument("--neural", type=Path, default=Path("forecasts/neuraltfr_backtest.csv"))
    parser.add_argument("--bayes", type=Path, default=Path("forecasts/bayestfr_backtest.csv"))
    parser.add_argument("--ihme", type=Path, default=None, help="optional IHME GBD 2021 forecast input")
    parser.add_argument("--spline", type=Path, default=None,
                        help="optional pooled spline quantile-regression forecasts")
    parser.add_argument("--out", type=Path, default=Path("forecasts/all_models.csv"))
    args = parser.parse_args()

    input_paths = [args.abm, args.neural, args.bayes]
    if args.spline is not None:
        input_paths.append(args.spline)
    if args.ihme is not None:
        input_paths.append(args.ihme)
    frames = [pd.read_csv(path) for path in input_paths]
    data = pd.concat(frames, ignore_index=True)
    missing = set(COLUMNS) - set(data.columns)
    if missing:
        raise SystemExit(f"Forecast exports lack required columns: {sorted(missing)}")
    expected_models = set(BASE_MODELS)
    if args.spline is not None:
        expected_models.add(SPLINE_MODEL)
    if args.ihme is not None:
        expected_models.add(IHME_MODEL)
    actual_models = set(data["model"].dropna().unique())
    if actual_models != expected_models:
        raise SystemExit(
            f"Expected exactly {sorted(expected_models)}; "
            f"found {sorted(actual_models)}"
        )
    if data.duplicated(KEYS).any():
        duplicates = data.loc[data.duplicated(KEYS, keep=False), KEYS].head(10)
        raise SystemExit(f"Duplicate forecast keys detected:\n{duplicates.to_string(index=False)}")

    ihme = data["model"] == IHME_MODEL
    if data.loc[ihme, ["q025", "median", "q975"]].isna().any().any():
        raise SystemExit("IHME GBD forecasts require lower, central and upper 95% values")
    if data.loc[ihme, ["q10", "q90"]].notna().any().any():
        raise SystemExit("IHME GBD supplies 95% intervals only; q10/q90 must remain empty")
    non_ihme = ~ihme
    if data.loc[non_ihme, ["q025", "q10", "median", "q90", "q975"]].isna().any().any():
        raise SystemExit("ABM, NeuralTFR, PooledSplineQR and BayesTFR forecasts must contain all five quantiles")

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
