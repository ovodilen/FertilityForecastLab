#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

from fertility_lab.wpp import prepare_wpp_panel


def main():
    parser = argparse.ArgumentParser(description="Build single-age population/exposure/ASFR/qx WPP panel.")
    parser.add_argument("--input", type=Path, default=Path("data/raw/wpp2024"))
    parser.add_argument("--out", type=Path, default=Path("data/processed/wpp2024_fertility_age.csv.gz"))
    parser.add_argument("--variant", default="Medium")
    args = parser.parse_args()
    panel = prepare_wpp_panel(args.input, args.out, args.variant)
    print(f"Wrote {len(panel):,} rows, {panel.iso3.nunique():,} ISO3 areas, "
          f"years {panel.year.min()}-{panel.year.max()} to {args.out}")
    missing = panel[["female_population_thousands", "female_exposure_thousands", "female_qx"]].isna().mean().round(4)
    print("missing shares:\n", missing.to_string())


if __name__ == "__main__":
    main()
