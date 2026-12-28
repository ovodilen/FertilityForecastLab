#!/usr/bin/env python3
"""Normalize NeuralTFR's empirical TFR source rows into a country-year panel.

The raw observed estimates are preserved separately. The model/evaluation panel
uses the annual median when several observed estimates exist for a country-year,
matching NeuralTFR's preprocessing convention.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def prepare_panel(frame: pd.DataFrame, iso_lookup: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    aliases = {"id": "loc_id", "name": "country", "TFR": "tfr", "year": "year"}
    frame = frame.rename(columns={key: value for key, value in aliases.items() if key in frame.columns})
    required = {"loc_id", "country", "year", "tfr"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Upstream panel lacks required fields: {sorted(missing)}")

    if "ISO3_code" in frame.columns:
        frame = frame.rename(columns={"ISO3_code": "iso3"})
    elif "iso3" not in frame.columns:
        if iso_lookup is None:
            raise ValueError("An ISO3 lookup from the WPP panel is required")
        mapping = iso_lookup[["loc_id", "iso3"]].drop_duplicates()
        mapping["loc_id"] = pd.to_numeric(mapping["loc_id"], errors="raise").astype(int)
        mapping["iso3"] = mapping["iso3"].astype("string").str.strip()
        mapping = mapping.drop_duplicates(subset=["loc_id"])
        frame = frame.merge(mapping, on="loc_id", how="left", validate="many_to_one")

    frame["loc_id"] = pd.to_numeric(frame["loc_id"], errors="raise").astype(int)
    frame["year"] = pd.to_numeric(frame["year"], errors="raise").astype(int)
    frame["tfr"] = pd.to_numeric(frame["tfr"], errors="coerce")
    observed = frame["tfr"].notna()
    if "is_projection" in frame.columns:
        projection = frame["is_projection"]
        if projection.dtype != bool:
            projection = projection.astype("string").str.strip().str.lower().isin({"1", "true", "yes", "y"})
        observed &= ~projection
    if "is_observed" in frame.columns:
        flag = frame["is_observed"]
        if flag.dtype != bool:
            flag = flag.astype("string").str.strip().str.lower().isin({"1", "true", "yes", "y"})
        observed &= flag

    raw = frame[observed].copy()
    raw["iso3"] = raw["iso3"].astype("string").str.strip()
    raw = raw.drop_duplicates(["loc_id", "year", "tfr", "source"] if "source" in raw.columns
                              else ["loc_id", "year", "tfr"])

    keys = ["iso3", "loc_id", "year"]
    mapped = raw[raw["iso3"].notna() & raw["iso3"].ne("")].copy()
    annual = mapped.groupby(keys, as_index=False).agg(
        country=("country", "first"),
        tfr=("tfr", "median"),
        n_observations=("tfr", "size"),
    )
    if "source" in raw.columns:
        sources = (mapped.assign(source=mapped["source"].fillna("Unknown").astype(str))
                   .groupby(keys)["source"].agg(lambda values: ";".join(sorted(set(values))))
                   .rename("sources").reset_index())
        annual = annual.merge(sources, on=keys, how="left", validate="one_to_one")
    annual["is_observed"] = True
    annual = annual.sort_values(["iso3", "year"]).reset_index(drop=True)
    return raw, annual


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("external/NeuralTFR/data/empirical_tfr.csv"))
    parser.add_argument("--out", type=Path, default=Path("data/processed/empirical_tfr.csv"))
    parser.add_argument("--raw-out", type=Path, default=Path("data/processed/empirical_tfr_raw.csv"))
    parser.add_argument("--wpp", type=Path, default=Path("data/processed/wpp2024_fertility_age.csv.gz"))
    args = parser.parse_args()

    frame = pd.read_csv(args.input, low_memory=False)
    lookup = None
    if not ({"ISO3_code", "iso3"} & set(frame.columns)):
        if not args.wpp.is_file():
            raise SystemExit("Need --wpp processed WPP panel to map UN location IDs to ISO3")
        lookup = pd.read_csv(args.wpp, usecols=["loc_id", "iso3"])
    try:
        raw, annual = prepare_panel(frame, lookup)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.raw_out.parent.mkdir(parents=True, exist_ok=True)
    raw.to_csv(args.raw_out, index=False)
    annual.to_csv(args.out, index=False)
    mapped_rows = int(raw["iso3"].notna().sum())
    print(f"Raw estimates: {len(raw):,}; unmapped rows: {len(raw) - mapped_rows:,}; "
          f"annual country-years: {len(annual):,}; {annual.iso3.nunique():,} ISO3 areas; "
          f"years {annual.year.min()}-{annual.year.max()}")
    print(f"Wrote {args.raw_out} and {args.out}")


if __name__ == "__main__":
    main()
