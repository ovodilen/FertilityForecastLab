#!/usr/bin/env python3
"""Scale HSE RFD ASFR to the native WPP2024 Russian 2023 TFR level."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

AGES = range(15, 50)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hse-asfr", type=Path, required=True)
    parser.add_argument("--wpp-panel", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    hse = pd.read_csv(args.hse_asfr)
    columns = [f"age_{age}" for age in AGES]
    missing = sorted({"year", *columns} - set(hse.columns))
    if missing:
        raise ValueError(f"HSE RFD file lacks columns: {missing}")
    row = hse.loc[hse["year"] == 2023]
    if len(row) != 1:
        raise ValueError("HSE RFD must contain exactly one 2023 ASFR row")
    hse_tfr = float(row[columns].iloc[0].sum())
    if not hse_tfr > 0:
        raise ValueError("HSE RFD 2023 TFR must be positive")

    wpp = pd.read_csv(
        args.wpp_panel,
        usecols=["iso3", "year", "age", "asfr_per_woman_year"],
    )
    wpp_rates = wpp.loc[
        (wpp["iso3"] == "RUS")
        & (wpp["year"] == 2023)
        & wpp["age"].between(15, 49),
        "asfr_per_woman_year",
    ]
    if len(wpp_rates) != 35 or wpp_rates.isna().any():
        raise ValueError("WPP2024 Russia 2023 must contain 35 nonmissing ASFR rates for ages 15–49")
    wpp_tfr = float(wpp_rates.sum())
    factor = wpp_tfr / hse_tfr

    scaled = hse.copy()
    scaled[columns] = scaled[columns].apply(pd.to_numeric, errors="raise") * factor
    args.out.parent.mkdir(parents=True, exist_ok=True)
    scaled.to_csv(args.out, index=False, compression="xz")
    print(
        f"Wrote {args.out}; native WPP 2023 TFR={wpp_tfr:.6f}; "
        f"native HSE 2023 TFR={hse_tfr:.6f}; factor={factor:.9f}; "
        f"scaled HSE 2023 TFR={hse_tfr * factor:.6f}"
    )


if __name__ == "__main__":
    main()
