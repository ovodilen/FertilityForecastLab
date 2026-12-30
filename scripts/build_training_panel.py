#!/usr/bin/env python3
"""Build a leakage-aware FFN country/origin/horizon training panel."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from fertility_lab.training_panel import build_training_panel


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        type=Path,
        default=Path("data/database/fertility_demography.duckdb"),
        help="Public WPP/WDI demographic database; download it from the project Release first.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/training"),
    )
    parser.add_argument("--start-origin-year", type=int, default=1960)
    parser.add_argument("--end-origin-year", type=int, default=2024)
    parser.add_argument(
        "--horizons",
        type=int,
        nargs="+",
        default=list(range(1, 16)),
        help="Forecast horizons in years.",
    )
    parser.add_argument(
        "--feature-lag-years",
        type=int,
        default=1,
        help="Only source years <= origin year minus this lag are eligible.",
    )
    parser.add_argument(
        "--tfr-lags",
        type=int,
        nargs="+",
        default=[1, 2, 3, 5],
    )
    parser.add_argument(
        "--cohort-lookback-years",
        type=int,
        default=10,
        help="Number of historical years retained for each cohort aged 15-49 at the feature cutoff.",
    )
    args = parser.parse_args()
    manifest = build_training_panel(
        args.database,
        args.output_dir,
        start_origin_year=args.start_origin_year,
        end_origin_year=args.end_origin_year,
        horizons=args.horizons,
        feature_lag_years=args.feature_lag_years,
        tfr_lags=args.tfr_lags,
        cohort_lookback_years=args.cohort_lookback_years,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
