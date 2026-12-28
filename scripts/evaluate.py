#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

from fertility_lab.evaluation import evaluate_to_files


def main():
    parser = argparse.ArgumentParser(description="Score unified forecasts against observed TFR.")
    parser.add_argument("--observed", type=Path, required=True,
                        help="CSV with iso3, year, tfr; only observed values belong here")
    parser.add_argument("--forecasts", type=Path, required=True,
                        help="CSV with model, iso3, origin, year and predictive quantiles")
    parser.add_argument("--out", type=Path, default=Path("reports/comparison"))
    args = parser.parse_args()
    result = evaluate_to_files(args.observed, args.forecasts, args.out)
    print(result.to_string(index=False))


if __name__ == "__main__":
    main()
