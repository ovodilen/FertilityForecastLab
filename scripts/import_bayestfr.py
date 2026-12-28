#!/usr/bin/env python3
"""Normalize BayesTFR's user-friendly projection summaries to common forecasts."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

VARIANTS = {
    "lower 95": "q025", "lower 80": "q10", "median": "median",
    "upper 80": "q90", "upper 95": "q975",
}


def import_summaries(summary_dir: Path, origins: list[int], horizon: int,
                     wpp_panel_file: Path, out_file: Path) -> pd.DataFrame:
    mapping = pd.read_csv(wpp_panel_file, usecols=["loc_id", "iso3"])
    mapping["loc_id"] = pd.to_numeric(mapping["loc_id"], errors="coerce")
    mapping["iso3"] = mapping["iso3"].astype("string").str.strip()
    mapping = mapping.dropna().drop_duplicates("loc_id")
    frames = []
    for origin in origins:
        path = summary_dir / f"summary_{origin}.csv"
        summary = pd.read_csv(path)
        required = {"variant", "country_code"}
        if required - set(summary.columns):
            raise ValueError(f"{path} must contain variant and country_code")
        years = [str(year) for year in range(origin + 1, origin + horizon + 1)]
        missing_years = set(years) - set(summary.columns)
        if missing_years:
            raise ValueError(f"{path} lacks forecast years: {sorted(missing_years)}")
        summary["loc_id"] = pd.to_numeric(summary["country_code"], errors="coerce")
        summary = summary[summary["variant"].isin(VARIANTS)].copy()
        long = summary.melt(id_vars=["loc_id", "variant"], value_vars=years,
                           var_name="year", value_name="value")
        long["year"] = long["year"].astype(int)
        wide = long.pivot_table(index=["loc_id", "year"], columns="variant", values="value", aggfunc="first")
        wide = wide.reset_index().rename(columns=VARIANTS)
        wide["origin"] = origin
        wide = wide.merge(mapping, on="loc_id", how="inner", validate="many_to_one")
        frames.append(wide)
    result = pd.concat(frames, ignore_index=True)
    result.insert(0, "model", "BayesTFR")
    result = result[["model", "iso3", "loc_id", "origin", "year", "q025", "q10", "median", "q90", "q975"]]
    out_file.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(out_file, index=False)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary-dir", type=Path, default=Path("results/bayestfr"))
    parser.add_argument("--origins", type=int, nargs="+", default=[1995, 2000, 2006])
    parser.add_argument("--horizon", type=int, default=15)
    parser.add_argument("--wpp-panel", type=Path, default=Path("data/processed/wpp2024_fertility_age.csv.gz"))
    parser.add_argument("--out", type=Path, default=Path("forecasts/bayestfr_backtest.csv"))
    args = parser.parse_args()
    result = import_summaries(args.summary_dir, args.origins, args.horizon, args.wpp_panel, args.out)
    print(f"Wrote {len(result):,} BayesTFR rows for {result.iso3.nunique():,} mapped ISO3 areas")


if __name__ == "__main__":
    main()
