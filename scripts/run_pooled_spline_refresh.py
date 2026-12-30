#!/usr/bin/env python3
"""Fit the pinned NeuralTFR paper's pooled spline baseline on a refreshed panel."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_forecast(
    upstream_root: Path,
    origin: int,
    output_dir: Path,
    jobs: int,
) -> dict:
    upstream_root = upstream_root.resolve()
    sys.path.insert(0, str(upstream_root))
    from baselines import regression

    # The upstream module defaults to the paper's original origin=2023.
    # Tasks carry the requested origin into worker processes explicitly.
    panel_path = upstream_root / "data" / "empirical_tfr.csv"
    panel = pd.read_csv(panel_path)
    if "year" not in panel or "id" not in panel or "TFR" not in panel:
        raise ValueError("Refreshed NeuralTFR panel must contain id, year and TFR columns")
    panel["year"] = pd.to_numeric(panel["year"], errors="raise").astype(int)
    if panel.empty or panel["year"].max() > origin:
        raise ValueError(f"Training panel contains data after origin={origin}")
    if not panel["year"].eq(origin).any():
        raise ValueError(f"Training panel has no observations at origin={origin}")

    regression.FORECAST_ORIGIN = origin
    tasks = regression.tasks(
        "forecast",
        "spline",
        regression.K,
        regression.LAMBDA["spline"],
        regression.THREADS["spline"],
        output_dir,
    )
    if not tasks or {int(task["origin"]) for task in tasks} != {origin}:
        raise ValueError(f"Expected pooled spline tasks only for origin={origin}")

    regression.run_stage("forecast", tasks, jobs, output_dir)

    predictions_path = output_dir / "forecast_predictions.parquet"
    model_path = output_dir / "models" / f"forecast_{origin}.npz"
    runs_path = output_dir / "forecast_runs.csv"
    for path in (predictions_path, model_path, runs_path):
        if not path.is_file():
            raise FileNotFoundError(f"Pooled spline training did not create {path}")

    predictions = pd.read_parquet(predictions_path)
    required = {
        "id", "period", "year", "row_set", "y_hat_025", "y_hat_100",
        "y_hat_500", "y_hat_900", "y_hat_975",
    }
    missing = required - set(predictions.columns)
    if missing:
        raise ValueError(f"Pooled spline output lacks columns {sorted(missing)}")
    forecasts = predictions.loc[
        predictions["period"].eq(origin) & predictions["row_set"].eq("test")
    ].copy()
    if forecasts.empty:
        raise ValueError("Pooled spline produced no test forecast rows")
    forecasts["id"] = pd.to_numeric(forecasts["id"], errors="raise").astype(int)
    forecasts["year"] = pd.to_numeric(forecasts["year"], errors="raise").astype(int)
    if forecasts.duplicated(["id", "year"]).any():
        raise ValueError("Pooled spline forecast has duplicate location/year rows")
    quantile_columns = ["y_hat_025", "y_hat_100", "y_hat_500", "y_hat_900", "y_hat_975"]
    quantiles = forecasts[quantile_columns].apply(pd.to_numeric, errors="raise").to_numpy(dtype=float)
    if not np.isfinite(quantiles).all():
        raise ValueError("Pooled spline forecast contains non-finite quantiles")
    if (quantiles[:, 1:] < quantiles[:, :-1]).any():
        raise ValueError("Pooled spline forecast quantiles cross")
    years = set(forecasts["year"])
    expected_years = set(range(origin + 1, origin + regression.HORIZON + 1))
    if years != expected_years:
        raise ValueError(
            f"Pooled spline forecast years differ from expected: "
            f"missing={sorted(expected_years - years)}, extra={sorted(years - expected_years)}"
        )

    manifest = {
        "model": "PooledSplineQR",
        "origin": int(origin),
        "forecast_years": sorted(years),
        "forecast_areas": int(forecasts["id"].nunique()),
        "forecast_rows": int(len(forecasts)),
        "training_panel_max_year": int(panel["year"].max()),
        "training_panel_rows": int(len(panel)),
        "training_panel_areas": int(panel["id"].nunique()),
        "upstream_commit": subprocess.check_output(
            ["git", "-C", str(upstream_root), "rev-parse", "HEAD"], text=True
        ).strip(),
        "training_panel_sha256": sha256(upstream_root / "data" / "empirical_tfr.csv"),
        "prediction_sha256": sha256(predictions_path),
        "model_sha256": sha256(model_path),
        "run_metadata_sha256": sha256(runs_path),
        "hyperparameters": {
            "history_length": int(regression.ENC_LEN),
            "forecast_horizon": int(regression.HORIZON),
            "recent_annual_changes": int(regression.K),
            "knots_per_predictor": int(regression.KNOTS["spline"]),
            "second_difference_penalty": float(regression.LAMBDA["spline"]),
            "adam_steps": int(regression.STEPS),
            "learning_rate": float(regression.LR),
            "torch_threads": int(regression.THREADS["spline"]),
            "quantiles": [float(q) for q in regression.QUANTILES],
        },
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream-root", type=Path, required=True)
    parser.add_argument("--origin", type=int, default=2025)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    manifest = run_forecast(args.upstream_root, args.origin, args.out, args.jobs)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
