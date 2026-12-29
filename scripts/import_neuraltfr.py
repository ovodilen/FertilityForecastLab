#!/usr/bin/env python3
"""Normalize pinned NeuralTFR test forecasts to the common schema."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

QUANTILE_MAP = {
    "y_hat_025": "q025", "y_hat_100": "q10", "y_hat_500": "median",
    "y_hat_900": "q90", "y_hat_975": "q975",
}


def import_predictions(prediction_file: Path, wpp_panel_file: Path, out_file: Path,
                       include_unbalanced: bool = False) -> pd.DataFrame:
    predictions = pd.read_parquet(prediction_file)
    required = {"id", "period", "year", "row_set", *QUANTILE_MAP}
    missing = required - set(predictions.columns)
    if missing:
        raise ValueError(f"NeuralTFR prediction file lacks columns: {sorted(missing)}")
    predictions = predictions[predictions["row_set"] == "test"].copy()
    if not include_unbalanced and "in_balanced" in predictions.columns:
        predictions = predictions[predictions["in_balanced"].fillna(False)].copy()
    mapping = pd.read_csv(wpp_panel_file, usecols=["loc_id", "iso3"])
    mapping["loc_id"] = pd.to_numeric(mapping["loc_id"], errors="coerce")
    mapping["iso3"] = mapping["iso3"].astype("string").str.strip()
    mapping = mapping.dropna().drop_duplicates("loc_id")
    predictions["loc_id"] = pd.to_numeric(predictions["id"], errors="raise").astype(int)
    predictions = predictions.merge(mapping, on="loc_id", how="inner", validate="many_to_one")
    grouped = predictions.groupby(["iso3", "loc_id", "period", "year"], as_index=False)[list(QUANTILE_MAP)].median()
    grouped = grouped.rename(columns={"period": "origin", **QUANTILE_MAP})
    grouped.insert(0, "model", "NeuralTFR")
    grouped = grouped[["model", "iso3", "loc_id", "origin", "year", "q025", "q10", "median", "q90", "q975"]]
    out_file.parent.mkdir(parents=True, exist_ok=True)
    grouped.to_csv(out_file, index=False)
    return grouped


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", type=Path, default=Path("external/NeuralTFR/results/neuraltfr/eval_predictions.parquet"))
    parser.add_argument("--wpp-panel", type=Path, default=Path("data/processed/wpp2024_fertility_age.csv.gz"))
    parser.add_argument("--include-unbalanced", action="store_true",
                        help="include all direct forecast rows; do not restrict to balanced historical outcomes")
    parser.add_argument("--out", type=Path, default=Path("forecasts/neuraltfr_backtest.csv"))
    args = parser.parse_args()
    result = import_predictions(args.predictions, args.wpp_panel, args.out, args.include_unbalanced)
    print(f"Wrote {len(result):,} NeuralTFR rows for {result.iso3.nunique():,} mapped ISO3 areas")


if __name__ == "__main__":
    main()
