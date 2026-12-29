#!/usr/bin/env python3
"""Normalize HSE Russian Fertility Database period workbooks for FertilityForecastLab."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

ASFR_FILE = "period_asfr_by_age_1946_2023.xlsx"
TFR_FILE = "period_tfr_1946_2023.xlsx"
MAB_FILE = "period_mean_age_1946_2023.xlsx"
YEARS = list(range(1946, 2024))
AGES = list(range(15, 50))


def _read_period_sheet(path: Path, sheet_name: str) -> pd.DataFrame:
    frame = pd.read_excel(path, sheet_name=sheet_name, header=2, engine="openpyxl")
    if "Year" not in frame.columns:
        raise ValueError(f"{path.name}:{sheet_name} has no Year column")
    frame = frame.dropna(subset=["Year"]).copy()
    frame["Year"] = pd.to_numeric(frame["Year"], errors="raise").astype(int)
    return frame


def normalize_workbooks(
    asfr_path: Path, tfr_path: Path, mab_path: Path
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return all-birth single-age ASFR (wide) and joined period indicators."""
    asfr = _read_period_sheet(asfr_path, "ASFR")
    age_columns = {}
    for column in asfr.columns:
        name = str(column)
        if name.startswith("BraOAT") and name[6:].isdigit():
            age = int(name[6:])
            if age in AGES:
                age_columns[age] = name
    missing = sorted(set(AGES) - set(age_columns))
    if missing:
        raise ValueError(f"HSE RFD ASFR workbook lacks single-age columns: {missing}")

    asfr_out = pd.DataFrame({"year": asfr["Year"]})
    for age in AGES:
        values = pd.to_numeric(asfr[age_columns[age]], errors="coerce")
        if values.isna().any():
            bad_years = asfr.loc[values.isna(), "Year"].tolist()
            raise ValueError(f"Missing all-birth ASFR for age {age}, years {bad_years[:10]}")
        asfr_out[f"age_{age}"] = values.astype(float)
    asfr_out = asfr_out.sort_values("year").reset_index(drop=True)

    tfr = _read_period_sheet(tfr_path, "TFR")
    mab = _read_period_sheet(mab_path, "MAB")
    tfr_columns = ["Year", "TFR", "TFR1", "TFR2", "TFR3", "TFR4", "TFR5"]
    mab_columns = ["Year", "MAB", "MAB1", "MAB2", "MAB3", "MAB4", "MAB5+"]
    for label, frame, columns in (
        ("TFR", tfr, tfr_columns),
        ("MAB", mab, mab_columns),
    ):
        missing_columns = sorted(set(columns) - set(frame.columns))
        if missing_columns:
            raise ValueError(f"HSE RFD {label} workbook lacks columns: {missing_columns}")

    period = tfr[tfr_columns].merge(mab[mab_columns], on="Year", how="inner", validate="one_to_one")
    period = period.rename(columns={
        "Year": "year",
        "TFR": "tfr",
        "TFR1": "tfr_order_1",
        "TFR2": "tfr_order_2",
        "TFR3": "tfr_order_3",
        "TFR4": "tfr_order_4",
        "TFR5": "tfr_order_5plus",
        "MAB": "mean_age_birth",
        "MAB1": "mean_age_order_1",
        "MAB2": "mean_age_order_2",
        "MAB3": "mean_age_order_3",
        "MAB4": "mean_age_order_4",
        "MAB5+": "mean_age_order_5plus",
    })
    period = period.sort_values("year").reset_index(drop=True)

    if asfr_out["year"].tolist() != YEARS:
        raise ValueError("HSE RFD ASFR years must cover every year from 1946 through 2023")
    if period["year"].tolist() != YEARS:
        raise ValueError("HSE RFD period indicator years must cover every year from 1946 through 2023")

    computed_tfr = asfr_out[[f"age_{age}" for age in AGES]].sum(axis=1)
    difference = (computed_tfr - period["tfr"]).abs()
    if float(difference.max()) > 0.001:
        worst = int(difference.idxmax())
        raise ValueError(
            "Sum of all-birth ASFR at ages 15-49 does not match the HSE RFD TFR "
            f"for year {int(asfr_out.loc[worst, 'year'])}: "
            f"{computed_tfr.iloc[worst]:.6f} versus {period.loc[worst, 'tfr']:.3f}"
        )
    return asfr_out, period


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("data/raw/russia_rfd"))
    parser.add_argument("--out-dir", type=Path, default=Path("data/processed"))
    args = parser.parse_args()

    asfr, period = normalize_workbooks(
        args.input_dir / ASFR_FILE,
        args.input_dir / TFR_FILE,
        args.input_dir / MAB_FILE,
    )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    asfr.to_csv(
        args.out_dir / "russia_hse_rfd_asfr.csv.gz",
        index=False, float_format="%.6f", compression="gzip",
    )
    period.to_csv(
        args.out_dir / "russia_hse_rfd_period.csv.gz",
        index=False, float_format="%.6f", compression="gzip",
    )
    print(
        f"Wrote HSE RFD: {len(asfr)} years of ASFR across {len(AGES)} maternal ages; "
        f"{period.iloc[-1]['year']} TFR={period.iloc[-1]['tfr']:.3f}"
    )


if __name__ == "__main__":
    main()
