"""Country-cluster bootstrap comparison of the trained FFN models."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


KEYS = ["split", "iso3", "loc_id", "origin", "year", "horizon"]
SPLITS = ("temporal_test", "country_holdout_test")


def _bootstrap_delta(
    frame: pd.DataFrame,
    left_error: str,
    right_error: str,
    *,
    replicates: int,
    seed: int,
) -> dict[str, Any]:
    """Bootstrap paired error differences, resampling whole countries."""
    valid = frame.loc[
        frame[left_error].notna() & frame[right_error].notna(),
        ["iso3", left_error, right_error],
    ].copy()
    if valid.empty:
        raise ValueError(f"No paired observations for {left_error} and {right_error}")

    valid["delta"] = valid[left_error] - valid[right_error]
    by_country = valid.groupby("iso3", sort=True)["delta"].agg(
        delta_sum="sum",
        n="size",
        macro_delta="mean",
    )
    sums = by_country["delta_sum"].to_numpy(dtype=np.float64)
    counts = by_country["n"].to_numpy(dtype=np.float64)
    macro = by_country["macro_delta"].to_numpy(dtype=np.float64)
    country_count = len(by_country)
    if country_count < 2:
        raise ValueError("Country-cluster bootstrap requires at least two countries")

    row_estimate = float(sums.sum() / counts.sum())
    macro_estimate = float(macro.mean())
    rng = np.random.default_rng(seed)
    row_samples = np.empty(replicates, dtype=np.float64)
    macro_samples = np.empty(replicates, dtype=np.float64)
    for index in range(replicates):
        selected = rng.integers(0, country_count, size=country_count)
        row_samples[index] = sums[selected].sum() / counts[selected].sum()
        macro_samples[index] = macro[selected].mean()

    def summary(samples: np.ndarray, estimate: float) -> dict[str, float]:
        low, high = np.quantile(samples, [0.025, 0.975])
        return {
            "estimate": estimate,
            "ci95_low": float(low),
            "ci95_high": float(high),
            "probability_delta_below_zero": float(np.mean(samples < 0)),
        }

    return {
        "n_rows": int(len(valid)),
        "n_countries": country_count,
        "row_weighted": summary(row_samples, row_estimate),
        "country_macro": summary(macro_samples, macro_estimate),
    }


def _load_forecasts(full_path: Path, static_path: Path) -> pd.DataFrame:
    full = pd.read_csv(full_path)
    static = pd.read_csv(static_path)
    required = set(KEYS + [
        "actual_tfr", "last_observed_tfr", "median",
    ])
    for label, frame in (("full", full), ("static-only", static)):
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(f"{label} forecast file lacks columns: {sorted(missing)}")
        if frame.duplicated(KEYS).any():
            raise ValueError(f"{label} forecast file has duplicate country/origin/horizon keys")

    full = full.rename(columns={
        "actual_tfr": "actual_full",
        "last_observed_tfr": "persistence_tfr_full",
        "median": "median_full",
    })
    static = static.rename(columns={
        "actual_tfr": "actual_static",
        "last_observed_tfr": "persistence_tfr_static",
        "median": "median_static",
    })
    merged = full.merge(
        static,
        on=KEYS,
        how="outer",
        validate="one_to_one",
        indicator=True,
    )
    if not merged["_merge"].eq("both").all():
        raise ValueError("Full and static-only forecast rows do not match exactly")
    merged = merged.drop(columns="_merge")
    if not np.allclose(
        merged["actual_full"],
        merged["actual_static"],
        equal_nan=True,
    ):
        raise ValueError("The paired models have different target TFR values")
    if not np.allclose(
        merged["persistence_tfr_full"],
        merged["persistence_tfr_static"],
        equal_nan=True,
    ):
        raise ValueError("The paired models have different persistence baselines")

    merged["actual"] = merged["actual_full"]
    merged["persistence"] = merged["persistence_tfr_full"]
    merged["full_error"] = np.abs(merged["actual"] - merged["median_full"])
    merged["static_error"] = np.abs(merged["actual"] - merged["median_static"])
    merged["persistence_error"] = np.abs(merged["actual"] - merged["persistence"])
    return merged


def _comparison(
    frame: pd.DataFrame,
    *,
    replicates: int,
    seed: int,
) -> dict[str, Any]:
    return {
        "full_minus_persistence": _bootstrap_delta(
            frame, "full_error", "persistence_error",
            replicates=replicates, seed=seed,
        ),
        "static_only_minus_persistence": _bootstrap_delta(
            frame, "static_error", "persistence_error",
            replicates=replicates, seed=seed + 1,
        ),
        "full_minus_static_only": _bootstrap_delta(
            frame, "full_error", "static_error",
            replicates=replicates, seed=seed + 2,
        ),
    }


def evaluate(
    full_path: Path,
    static_path: Path,
    *,
    replicates: int = 5000,
    seed: int = 1234,
) -> dict[str, Any]:
    if replicates < 100:
        raise ValueError("Use at least 100 bootstrap replicates")
    forecasts = _load_forecasts(full_path, static_path)
    result: dict[str, Any] = {
        "schema_version": "1.0.0",
        "method": "paired country-cluster bootstrap",
        "bootstrap_replicates": replicates,
        "seed": seed,
        "resampling_unit": "ISO3 country; all its forecast origins and horizons move together",
        "interpretation": (
            "Negative MAE differences favour the left-hand model. Confidence intervals "
            "are percentile intervals from the country-cluster bootstrap; horizons and "
            "origins within each country are not treated as independent clusters."
        ),
        "splits": {},
    }
    for split_index, split in enumerate(SPLITS):
        sample = forecasts.loc[forecasts["split"] == split].copy()
        if sample.empty:
            raise ValueError(f"No forecast rows for {split}")
        result["splits"][split] = {
            "n_rows": int(len(sample)),
            "n_countries": int(sample["iso3"].nunique()),
            **_comparison(
                sample,
                replicates=replicates,
                seed=seed + split_index * 10,
            ),
        }

    temporal = forecasts.loc[forecasts["split"] == "temporal_test"].copy()
    heldout = forecasts.loc[forecasts["split"] == "country_holdout_test"].copy()
    if temporal.empty or heldout.empty:
        raise ValueError("Both temporal and country-held-out forecast splits are required")
    # Routing diagnostic: use the full model for countries represented in training
    # (temporal-test split) and the static-only fallback for entirely held-out countries.
    temporal["routed_error"] = temporal["full_error"]
    heldout["routed_error"] = heldout["static_error"]
    routed = pd.concat([temporal, heldout], ignore_index=True)
    result["country_coverage_routing_diagnostic"] = {
        "policy": "full model for trained-country temporal forecasts; static-only fallback for unseen-country forecasts",
        "n_rows": int(len(routed)),
        "n_countries": int(routed["iso3"].nunique()),
        "routed_minus_persistence": _bootstrap_delta(
            routed, "routed_error", "persistence_error",
            replicates=replicates, seed=seed + 100,
        ),
        "routed_minus_full_everywhere": _bootstrap_delta(
            routed, "routed_error", "full_error",
            replicates=replicates, seed=seed + 101,
        ),
        "routed_minus_static_everywhere": _bootstrap_delta(
            routed, "routed_error", "static_error",
            replicates=replicates, seed=seed + 102,
        ),
    }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", type=Path, required=True)
    parser.add_argument("--static-only", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--bootstrap-replicates", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=1234)
    args = parser.parse_args()
    result = evaluate(
        args.full,
        args.static_only,
        replicates=args.bootstrap_replicates,
        seed=args.seed,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
