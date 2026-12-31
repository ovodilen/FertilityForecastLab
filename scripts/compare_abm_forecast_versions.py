#!/usr/bin/env python3
"""Compare two ABM implementations on identical country/origin/year outcomes."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from fertility_lab.metrics import (
    interval_coverage,
    interval_score,
    mae,
    pinball_loss,
    rmse,
    smape,
)

KEYS = ["iso3", "origin", "year"]
FORECAST_FIELDS = ["median", "q025", "q10", "q90", "q975"]


def _load_forecasts(
    forecast_source: pd.DataFrame | Path,
    observed: pd.DataFrame,
    label: str,
) -> pd.DataFrame:
    forecasts = (
        forecast_source.copy()
        if isinstance(forecast_source, pd.DataFrame)
        else pd.read_csv(forecast_source)
    )
    required = {"iso3", "origin", "year", *FORECAST_FIELDS}
    if not required.issubset(forecasts.columns):
        raise ValueError(f"{label} forecast file lacks: {sorted(required - set(forecasts.columns))}")
    if "model" in forecasts.columns:
        if not forecasts.model.eq("ABM-reconstruction").all():
            raise ValueError(f"{label} forecast file must contain only ABM-reconstruction rows")
    forecasts = forecasts.copy()
    forecasts["origin"] = pd.to_numeric(forecasts.origin, errors="raise").astype(int)
    forecasts["year"] = pd.to_numeric(forecasts.year, errors="raise").astype(int)
    for column in FORECAST_FIELDS:
        forecasts[column] = pd.to_numeric(forecasts[column], errors="coerce")
    if forecasts.duplicated(KEYS).any():
        raise ValueError(f"{label} forecast file contains duplicate country/origin/year rows")
    merged = forecasts.merge(observed, on=["iso3", "year"], how="inner", validate="many_to_one")
    merged = merged.dropna(subset=["tfr", *FORECAST_FIELDS])
    if merged.empty:
        raise ValueError(f"{label} forecasts have no finite observed outcomes")
    return merged[KEYS + ["tfr", *FORECAST_FIELDS]]


def _score(frame: pd.DataFrame, version: str) -> dict[str, float | int | str]:
    y = frame.tfr.to_numpy(dtype=float)
    median = frame["median"].to_numpy(dtype=float)
    q10 = frame.q10.to_numpy(dtype=float)
    q90 = frame.q90.to_numpy(dtype=float)
    q025 = frame.q025.to_numpy(dtype=float)
    q975 = frame.q975.to_numpy(dtype=float)
    return {
        "version": version,
        "n_country_origin_years": len(frame),
        "n_countries": frame.iso3.nunique(),
        "MAE": mae(y, median),
        "RMSE": rmse(y, median),
        "sMAPE_pct": smape(y, median),
        "bias": float(np.mean(median - y)),
        "coverage_80": interval_coverage(y, q10, q90),
        "coverage_95": interval_coverage(y, q025, q975),
        "winkler_80": interval_score(y, q10, q90, 0.20),
        "winkler_95": interval_score(y, q025, q975, 0.05),
        "pinball_10": pinball_loss(y, q10, 0.10),
        "pinball_50": pinball_loss(y, median, 0.50),
        "pinball_90": pinball_loss(y, q90, 0.90),
    }


def compare_versions(
    old_forecasts: pd.DataFrame,
    new_forecasts: pd.DataFrame,
    observed: pd.DataFrame,
    *,
    bootstrap_replicates: int = 20_000,
    seed: int = 20270101,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    """Compare old/new ABM on the strict intersection and bootstrap whole countries."""
    required_observed = {"iso3", "year", "tfr"}
    if not required_observed.issubset(observed.columns):
        raise ValueError(f"observed panel lacks: {sorted(required_observed - set(observed.columns))}")
    annual_observed = (
        observed[["iso3", "year", "tfr"]]
        .dropna(subset=["tfr"])
        .groupby(["iso3", "year"], as_index=False)
        .tfr.median()
    )

    old = _load_forecasts(old_forecasts, annual_observed, "old")
    new = _load_forecasts(new_forecasts, annual_observed, "new")
    old = old.rename(columns={column: f"{column}_old" for column in FORECAST_FIELDS})
    new = new.rename(columns={column: f"{column}_new" for column in FORECAST_FIELDS})
    paired = old.merge(
        new,
        on=KEYS + ["tfr"],
        how="inner",
        validate="one_to_one",
    )
    if paired.empty:
        raise ValueError("old and new ABM versions have no common observed forecast cells")

    score_rows = []
    for version in ("old", "new"):
        frame = paired[KEYS + ["tfr", *[f"{column}_{version}" for column in FORECAST_FIELDS]]].copy()
        frame = frame.rename(columns={f"{column}_{version}": column for column in FORECAST_FIELDS})
        score_rows.append(_score(frame, version))
    overall = pd.DataFrame(score_rows)

    origin_rows = []
    for origin, block in paired.groupby("origin", sort=True):
        for version in ("old", "new"):
            frame = block[KEYS + ["tfr", *[f"{column}_{version}" for column in FORECAST_FIELDS]]].copy()
            frame = frame.rename(columns={f"{column}_{version}": column for column in FORECAST_FIELDS})
            row = _score(frame, version)
            row["origin"] = int(origin)
            origin_rows.append(row)
    by_origin = pd.DataFrame(origin_rows)

    country_rows = []
    for iso3, block in paired.groupby("iso3", sort=True):
        for version in ("old", "new"):
            error = block[f"median_{version}"].to_numpy(float) - block.tfr.to_numpy(float)
            country_rows.append({
                "iso3": iso3,
                "version": version,
                "n_country_origin_years": len(block),
                "MAE": float(np.mean(np.abs(error))),
                "RMSE": float(np.sqrt(np.mean(np.square(error)))),
                "bias": float(np.mean(error)),
            })
    by_country = pd.DataFrame(country_rows)

    country_wide = by_country.pivot(index="iso3", columns="version", values="MAE")
    if not {"old", "new"}.issubset(country_wide.columns):
        raise ValueError("country-level paired MAE is missing an ABM version")
    country_delta = (country_wide["new"] - country_wide["old"]).to_numpy(float)
    if len(country_delta) < 2:
        raise ValueError("at least two countries are required for cluster bootstrap")
    rng = np.random.default_rng(seed)
    samples = rng.choice(
        country_delta,
        size=(bootstrap_replicates, len(country_delta)),
        replace=True,
    ).mean(axis=1)
    bootstrap = {
        "estimand": "country-macro MAE(new) - country-macro MAE(old)",
        "n_countries": int(len(country_delta)),
        "bootstrap_replicates": int(bootstrap_replicates),
        "seed": int(seed),
        "mean_difference": float(country_delta.mean()),
        "ci95_low": float(np.quantile(samples, 0.025)),
        "ci95_high": float(np.quantile(samples, 0.975)),
        "bootstrap_probability_new_lower_mae": float(np.mean(samples < 0)),
        "interpretation": (
            "Exploratory only: the bootstrap resamples whole countries, but the number "
            "of independent country clusters is small."
        ),
    }
    diagnostics = {
        "common_country_origin_years": int(len(paired)),
        "common_countries": sorted(paired.iso3.unique().tolist()),
        "origins": sorted(paired.origin.unique().astype(int).tolist()),
        "forecast_horizon_years": sorted(
            (paired.year - paired.origin).astype(int).unique().tolist()
        ),
        "mean_absolute_change_in_median_forecast": float(
            np.mean(np.abs(paired.median_new - paired.median_old))
        ),
        "mean_signed_change_in_median_forecast": float(
            np.mean(paired.median_new - paired.median_old)
        ),
    }
    return overall, by_origin, by_country, {"bootstrap": bootstrap, "diagnostics": diagnostics}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old-forecasts", type=Path, required=True)
    parser.add_argument("--new-forecasts", type=Path, required=True)
    parser.add_argument("--observed", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--old-run-id", default="")
    parser.add_argument("--new-run-id", default="")
    parser.add_argument("--old-revision", default="")
    parser.add_argument("--new-revision", default="")
    parser.add_argument("--bootstrap-replicates", type=int, default=20_000)
    parser.add_argument("--seed", type=int, default=20270101)
    args = parser.parse_args()
    if args.bootstrap_replicates < 100:
        raise ValueError("bootstrap_replicates must be at least 100")

    overall, by_origin, by_country, analysis = compare_versions(
        args.old_forecasts,
        args.new_forecasts,
        pd.read_csv(args.observed),
        bootstrap_replicates=args.bootstrap_replicates,
        seed=args.seed,
    )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    overall.to_csv(args.out_dir / "overall.csv", index=False)
    by_origin.to_csv(args.out_dir / "by_origin.csv", index=False)
    by_country.to_csv(args.out_dir / "by_country.csv", index=False)
    manifest = {
        "old_run_id": args.old_run_id,
        "new_run_id": args.new_run_id,
        "old_revision": args.old_revision,
        "new_revision": args.new_revision,
        "old_forecasts_sha256": _sha256(args.old_forecasts),
        "new_forecasts_sha256": _sha256(args.new_forecasts),
        "observed_sha256": _sha256(args.observed),
        **analysis,
    }
    (args.out_dir / "comparison_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(overall.to_string(index=False))
    print(json.dumps(analysis, ensure_ascii=False, indent=2))


def _sha256(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


if __name__ == "__main__":
    main()
