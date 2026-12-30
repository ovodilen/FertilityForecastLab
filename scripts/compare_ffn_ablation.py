#!/usr/bin/env python3
"""Compare the full FertilityFusionNet with the matched static-only ablation."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


KEYS = ["split", "horizon"]


def compare(full_path: Path, static_path: Path) -> pd.DataFrame:
    full = pd.read_csv(full_path)
    static = pd.read_csv(static_path)
    for label, frame in (("full", full), ("static-only", static)):
        missing = set(KEYS + [
            "n", "n_countries", "MAE", "RMSE",
            "model_MAE_on_baseline_subset", "model_RMSE_on_baseline_subset",
            "baseline_last_tfr_MAE", "baseline_last_tfr_RMSE",
            "baseline_last_tfr_n", "pinball_50",
        ]) - set(frame.columns)
        if missing:
            raise ValueError(f"{label} metrics lack columns: {sorted(missing)}")
        if frame.duplicated(KEYS).any():
            raise ValueError(f"{label} metrics contain duplicate split/horizon rows")

    for key in ("n", "n_countries"):
        if key not in full.columns or key not in static.columns:
            raise ValueError(f"both models must report {key}")
    left = full.rename(columns={
        "n": "full_n",
        "n_countries": "full_n_countries",
        "MAE": "full_MAE",
        "RMSE": "full_RMSE",
        "baseline_last_tfr_MAE": "full_baseline_MAE",
        "baseline_last_tfr_RMSE": "full_baseline_RMSE",
        "model_MAE_on_baseline_subset": "full_MAE_on_baseline_subset",
        "model_RMSE_on_baseline_subset": "full_RMSE_on_baseline_subset",
        "baseline_last_tfr_n": "full_baseline_n",
        "pinball_50": "full_pinball_50",
        "coverage_80": "full_coverage_80",
        "coverage_95": "full_coverage_95",
    })
    right = static.rename(columns={
        "n": "static_only_n",
        "n_countries": "static_only_n_countries",
        "MAE": "static_only_MAE",
        "RMSE": "static_only_RMSE",
        "model_MAE_on_baseline_subset": "static_only_MAE_on_baseline_subset",
        "model_RMSE_on_baseline_subset": "static_only_RMSE_on_baseline_subset",
        "baseline_last_tfr_MAE": "static_only_baseline_MAE",
        "baseline_last_tfr_RMSE": "static_only_baseline_RMSE",
        "baseline_last_tfr_n": "static_only_baseline_n",
        "pinball_50": "static_only_pinball_50",
        "coverage_80": "static_only_coverage_80",
        "coverage_95": "static_only_coverage_95",
    })
    merged = left.merge(
        right,
        on=KEYS,
        how="outer",
        validate="one_to_one",
        indicator=True,
    )
    if not merged["_merge"].eq("both").all():
        raise ValueError("Full and static-only models do not have identical split/horizon score rows")
    merged = merged.drop(columns="_merge")
    if not merged["full_n"].equals(merged["static_only_n"]):
        raise ValueError("Full and static-only models scored different sample counts")
    if not merged["full_n_countries"].equals(merged["static_only_n_countries"]):
        raise ValueError("Full and static-only models scored different country counts")
    merged["full_minus_static_MAE"] = merged["full_MAE"] - merged["static_only_MAE"]
    merged["cohort_MAE_improvement_pct"] = (
        100.0 * (merged["static_only_MAE"] - merged["full_MAE"])
        / merged["static_only_MAE"].where(merged["static_only_MAE"] != 0)
    )
    if not merged["full_baseline_n"].equals(merged["static_only_baseline_n"]):
        raise ValueError("Full and static-only models used different persistence-baseline subsets")
    if not merged["full_baseline_MAE"].equals(merged["static_only_baseline_MAE"]):
        raise ValueError("Full and static-only models report different persistence-baseline MAE")
    merged["full_minus_baseline_MAE"] = (
        merged["full_MAE_on_baseline_subset"] - merged["full_baseline_MAE"]
    )
    merged["static_minus_baseline_MAE"] = (
        merged["static_only_MAE_on_baseline_subset"] - merged["static_only_baseline_MAE"]
    )
    return merged.sort_values(KEYS).reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", type=Path, required=True)
    parser.add_argument("--static-only", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = compare(args.full, args.static_only)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.out, index=False)
    print(
        f"Compared {len(result)} split/horizon cells; "
        f"full FFN beats static-only in {(result['full_minus_static_MAE'] < 0).sum()} cells; "
        f"full FFN beats last-TFR baseline in {(result['full_minus_baseline_MAE'] < 0).sum()} cells."
    )


if __name__ == "__main__":
    main()
