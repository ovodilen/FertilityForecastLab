#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

from fertility_lab.demographic_database import build_database


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build the source-aware demographic DuckDB for FertilityFusionNet."
    )
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw/demographic_database"))
    parser.add_argument("--database", type=Path,
                        default=Path("data/database/fertility_demography.duckdb"))
    parser.add_argument("--empirical-tfr", type=Path,
                        default=Path("data/processed/empirical_tfr.csv"))
    parser.add_argument("--wpp-panel", type=Path,
                        default=Path("data/processed/wpp2024_fertility_age.csv.gz"))
    parser.add_argument("--start-year", type=int, default=1960)
    parser.add_argument("--end-year", type=int, default=2026)
    parser.add_argument("--timeout", type=int, default=90)
    args = parser.parse_args()
    if args.start_year > args.end_year:
        parser.error("--start-year must be <= --end-year")
    manifest = build_database(
        raw_dir=args.raw_dir,
        db_path=args.database,
        empirical_tfr_path=args.empirical_tfr,
        wpp_panel_path=args.wpp_panel,
        start_year=args.start_year,
        end_year=args.end_year,
        timeout=args.timeout,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
