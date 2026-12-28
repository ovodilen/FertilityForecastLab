#!/usr/bin/env python3
"""Build an origin-truncated annual BayesTFR input in its expected wide format.

Observed country-year estimates are reduced to their median, then only interior
missing years are linearly interpolated. No leading or post-last-observation
values are fabricated; `last.observed` remains country-specific.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def build_input(panel: pd.DataFrame, origin: int, start_year: int = 1950) -> pd.DataFrame:
    required = {"loc_id", "country", "year", "tfr"}
    missing = required - set(panel.columns)
    if missing:
        raise ValueError(f"Panel must have columns {sorted(required)}")

    data = panel.loc[panel["year"] <= origin, ["loc_id", "country", "year", "tfr"]].copy()
    data["loc_id"] = pd.to_numeric(data["loc_id"], errors="raise").astype(int)
    data["year"] = pd.to_numeric(data["year"], errors="raise").astype(int)
    data["tfr"] = pd.to_numeric(data["tfr"], errors="coerce")
    data = data.dropna(subset=["tfr"])
    if data.empty:
        raise ValueError("No observed TFR values remain at or before the forecast origin")

    annual = data.groupby(["loc_id", "country", "year"], as_index=False)["tfr"].median()
    rows = []
    years = list(range(start_year, origin + 1))
    for (loc_id, country), group in annual.groupby(["loc_id", "country"], sort=True):
        series = group.set_index("year")["tfr"].reindex(years)
        last_observed = int(group.loc[group["tfr"].notna(), "year"].max())
        filled = series.interpolate(method="linear", limit_area="inside")
        row = {"country": country, "country_code": int(loc_id)}
        row.update({year: (float(filled.loc[year]) if pd.notna(filled.loc[year]) else pd.NA)
                    for year in years})
        row["last.observed"] = last_observed
        rows.append(row)
    return pd.DataFrame(rows, columns=["country", "country_code", *years, "last.observed"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, required=True, help="Annual observed panel with loc_id,country,year,tfr")
    parser.add_argument("--origin", type=int, required=True)
    parser.add_argument("--start-year", type=int, default=1950)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.origin < args.start_year:
        raise SystemExit("--origin must be >= --start-year")
    panel = pd.read_csv(args.panel)
    try:
        wide = build_input(panel, args.origin, args.start_year)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    args.out.parent.mkdir(parents=True, exist_ok=True)
    wide.to_csv(args.out, sep="\t", index=False, na_rep="")
    print(f"Wrote {len(wide):,} country histories through {args.origin} to {args.out}")
    print("last.observed is the final empirical observation year for each country; "
          "only internal gaps are interpolated.")


if __name__ == "__main__":
    main()
