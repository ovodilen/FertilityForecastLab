#!/usr/bin/env python3
"""Import the authors' recorded pooled spline quantile-regression forecasts."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

QUANTILE_MAP = {
    "y_hat_025": "q025",
    "y_hat_100": "q10",
    "y_hat_500": "median",
    "y_hat_900": "q90",
    "y_hat_975": "q975",
}
QUANTILES = list(QUANTILE_MAP.values())
OUTPUT_COLUMNS = [
    "model", "iso3", "loc_id", "origin", "year",
    "q025", "q10", "median", "q90", "q975",
]


def import_predictions(
    prediction_file: Path,
    wpp_panel_file: Path,
    out_file: Path,
    include_unbalanced: bool = False,
) -> pd.DataFrame:
    predictions = pd.read_parquet(prediction_file)
    required = {"id", "period", "year", "row_set", *QUANTILE_MAP}
    missing = required - set(predictions.columns)
    if missing:
        raise ValueError(f"Pooled spline predictions lack columns: {sorted(missing)}")

    predictions = predictions.loc[predictions["row_set"] == "test"].copy()
    if not include_unbalanced and "in_balanced" in predictions.columns:
        predictions = predictions.loc[predictions["in_balanced"].fillna(False)].copy()
    if predictions.empty:
        raise ValueError("No eligible pooled spline test forecasts remain")

    mapping = pd.read_csv(wpp_panel_file, usecols=["loc_id", "iso3"])
    mapping["loc_id"] = pd.to_numeric(mapping["loc_id"], errors="coerce")
    mapping["iso3"] = mapping["iso3"].astype("string").str.strip()
    mapping = mapping.dropna()
    if mapping.groupby("loc_id")["iso3"].nunique().gt(1).any():
        raise ValueError("WPP loc_id maps to more than one ISO3 code")
    if mapping.groupby("iso3")["loc_id"].nunique().gt(1).any():
        raise ValueError("WPP ISO3 code maps to more than one loc_id")
    mapping = mapping.drop_duplicates("loc_id")

    predictions["loc_id"] = pd.to_numeric(predictions["id"], errors="raise").astype(int)
    predictions["origin"] = pd.to_numeric(predictions["period"], errors="raise").astype(int)
    predictions["year"] = pd.to_numeric(predictions["year"], errors="raise").astype(int)
    predictions = predictions.merge(mapping, on="loc_id", how="inner", validate="many_to_one")
    if predictions.empty:
        raise ValueError("No pooled spline locations matched the WPP ISO3 mapping")

    grouped = (
        predictions.groupby(["iso3", "loc_id", "origin", "year"], as_index=False)[list(QUANTILE_MAP)]
        .median()
        .rename(columns=QUANTILE_MAP)
    )
    grouped.insert(0, "model", "PooledSplineQR")
    result = grouped[OUTPUT_COLUMNS].copy()

    if (result["year"] <= result["origin"]).any():
        raise ValueError("Pooled spline output contains years at or before its forecast origin")
    if result[QUANTILES].isna().any().any():
        raise ValueError("Pooled spline forecasts must provide all five quantiles")
    ordered = (
        (result["q025"] <= result["q10"])
        & (result["q10"] <= result["median"])
        & (result["median"] <= result["q90"])
        & (result["q90"] <= result["q975"])
    )
    if not ordered.all():
        raise ValueError("Pooled spline forecast quantiles cross")

    result = result.sort_values(["origin", "iso3", "year"]).reset_index(drop=True)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(out_file, index=False)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--predictions",
        type=Path,
        default=Path("external/NeuralTFR/results/baselines/spline/eval_predictions.parquet"),
    )
    parser.add_argument(
        "--wpp-panel",
        type=Path,
        default=Path("data/processed/wpp2024_fertility_age.csv.gz"),
    )
    parser.add_argument("--include-unbalanced", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("forecasts/pooled_spline.csv"))
    args = parser.parse_args()
    result = import_predictions(
        args.predictions, args.wpp_panel, args.out, args.include_unbalanced
    )
    print(
        f"Wrote {len(result):,} PooledSplineQR rows for "
        f"{result.iso3.nunique():,} mapped ISO3 areas"
    )


if __name__ == "__main__":
    main()
