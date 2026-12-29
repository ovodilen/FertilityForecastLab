#!/usr/bin/env python3
"""Import the pinned IHME GBD 2021 reference TFR forecasts to the lab schema.

IHME rows are mapped to WPP ISO3 areas by normalized location name. The raw
IHME file stays in the external NeuralTFR checkout; it is not copied into this
repository or uploaded as a workflow artifact.
"""
from __future__ import annotations

import argparse
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

ORIGIN = 2021
REFERENCE_SCENARIO = "Reference"
FORECAST_START = ORIGIN + 1
FORECAST_END = 2100

# WPP location IDs whose display names differ from the GBD file. The first six
# reproduce the pinned NeuralTFR comparison; five further aliases complete the
# country/territory overlap with the WPP panel.
GBD_NAME_OVERRIDES = {
    180: "Democratic Republic of the Congo",
    410: "Republic of Korea",
    498: "Republic of Moldova",
    528: "Netherlands",
    826: "United Kingdom",
    850: "United States Virgin Islands",
    144: "Sri Lanka",
    275: "Palestine",
    408: "Democratic People's Republic of Korea",
    729: "Sudan",
    834: "United Republic of Tanzania",
    583: "Micronesia (Federated States of)",
    158: "Taiwan (Province of China)",
}

REQUIRED = {
    "location_id", "location_name", "year_id", "measure_name", "metric_id",
    "metric_name", "scenario_id", "scenario_name", "val", "upper", "lower",
}
OUTPUT_COLUMNS = [
    "model", "iso3", "loc_id", "origin", "year",
    "q025", "q10", "median", "q90", "q975",
]


def normalize_name(value: object) -> str:
    ascii_name = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", ascii_name.lower())


def location_mapping(wpp_panel_file: Path, gbd: pd.DataFrame) -> pd.DataFrame:
    mapping = pd.read_csv(wpp_panel_file, usecols=["loc_id", "iso3", "country"])
    mapping["loc_id"] = pd.to_numeric(mapping["loc_id"], errors="coerce")
    mapping["iso3"] = mapping["iso3"].astype("string").str.strip()
    mapping["country"] = mapping["country"].astype("string").str.strip()
    mapping = mapping.dropna(subset=["loc_id", "iso3", "country"])
    mapping["loc_id"] = mapping["loc_id"].astype(int)
    if mapping.groupby("loc_id")["iso3"].nunique().gt(1).any():
        raise ValueError("WPP loc_id maps to more than one ISO3 code")
    mapping = mapping.drop_duplicates("loc_id")
    gbd_names = sorted(gbd["location_name"].dropna().astype(str).unique())
    lookup: dict[str, str] = {}
    for name in gbd_names:
        key = normalize_name(name)
        if key in lookup and lookup[key] != name:
            raise ValueError(f"GBD location names normalize to the same key: {lookup[key]!r}, {name!r}")
        lookup[key] = name
    mapping["gbd_location_name"] = [
        GBD_NAME_OVERRIDES.get(loc_id, lookup.get(normalize_name(country)))
        for loc_id, country in zip(mapping["loc_id"], mapping["country"])
    ]
    mapping = mapping.dropna(subset=["gbd_location_name"])
    if mapping["gbd_location_name"].duplicated().any():
        duplicates = mapping.loc[
            mapping["gbd_location_name"].duplicated(keep=False),
            ["loc_id", "iso3", "country", "gbd_location_name"],
        ]
        raise ValueError(f"GBD location name maps to multiple WPP areas:\n{duplicates.to_string(index=False)}")
    return mapping[["loc_id", "iso3", "gbd_location_name"]]


def import_gbd(
    gbd_file: Path,
    wpp_panel_file: Path,
    out_file: Path,
    min_mapped_locations: int = 204,
) -> pd.DataFrame:
    gbd = pd.read_csv(gbd_file, low_memory=False)
    missing = REQUIRED - set(gbd.columns)
    if missing:
        raise ValueError(f"IHME GBD file lacks columns: {sorted(missing)}")

    gbd = gbd.loc[
        (gbd["measure_name"] == "Total Fertility Rate")
        & (gbd["metric_id"] == 3)
        & (gbd["metric_name"] == "Rate")
        & (gbd["scenario_id"] == 0)
        & (gbd["scenario_name"] == REFERENCE_SCENARIO)
    ].copy()
    if gbd.empty:
        raise ValueError("IHME GBD file contains no Reference total-fertility-rate rows")

    for column in ["year_id", "val", "lower", "upper"]:
        gbd[column] = pd.to_numeric(gbd[column], errors="coerce")
    gbd = gbd.loc[
        gbd["year_id"].between(FORECAST_START, FORECAST_END)
        & gbd[["val", "lower", "upper"]].notna().all(axis=1)
    ].copy()
    if gbd.empty:
        raise ValueError("IHME GBD file contains no valid Reference forecasts for 2022–2100")

    mapping = location_mapping(wpp_panel_file, gbd)
    mapped_gbd_names = set(mapping["gbd_location_name"])
    unmatched_gbd_names = sorted(set(gbd["location_name"].dropna()) - mapped_gbd_names)
    gbd = gbd.merge(
        mapping,
        left_on="location_name",
        right_on="gbd_location_name",
        how="inner",
        validate="many_to_one",
    )
    mapped_locations = gbd["iso3"].nunique()
    if mapped_locations < min_mapped_locations:
        raise ValueError(
            f"Only {mapped_locations} IHME locations mapped to WPP ISO3; "
            f"expected at least {min_mapped_locations}. "
            f"Unmatched GBD location names: {unmatched_gbd_names}"
        )

    if gbd.duplicated(["iso3", "year_id"]).any():
        duplicates = gbd.loc[
            gbd.duplicated(["iso3", "year_id"], keep=False),
            ["location_name", "iso3", "year_id", "scenario_name"],
        ].head(10)
        raise ValueError(f"IHME GBD has duplicate Reference country-year rows:\n{duplicates}")

    ordered = (
        (gbd["lower"] <= gbd["val"])
        & (gbd["val"] <= gbd["upper"])
        & (gbd["lower"] > 0)
    )
    if not ordered.all():
        raise ValueError("IHME GBD forecast uncertainty bounds are not ordered around TFR")

    result = pd.DataFrame({
        "model": "IHME GBD 2021",
        "iso3": gbd["iso3"].astype(str),
        "loc_id": gbd["loc_id"].astype(int),
        "origin": ORIGIN,
        "year": gbd["year_id"].astype(int),
        "q025": gbd["lower"].astype(float),
        "q10": np.nan,
        "median": gbd["val"].astype(float),
        "q90": np.nan,
        "q975": gbd["upper"].astype(float),
    })
    result = result[OUTPUT_COLUMNS].sort_values(["iso3", "year"]).reset_index(drop=True)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(out_file, index=False)

    print(
        f"Wrote {len(result):,} IHME GBD Reference rows for {mapped_locations} WPP ISO3 areas; "
        f"years {result.year.min()}–{result.year.max()}; origin={ORIGIN}."
    )
    print("Only 95% uncertainty intervals are published by this adapter; q10/q90 remain empty.")
    print("Keep IHME source/output rows outside public repository and workflow artifacts.")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--gbd",
        type=Path,
        default=Path("external/NeuralTFR/data/raw/gbd2021/GBD_1950_2100_TFR.CSV"),
    )
    parser.add_argument(
        "--wpp-panel",
        type=Path,
        default=Path("data/processed/wpp2024_fertility_age.csv.gz"),
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("forecasts/longrun/ihme_gbd2021_2021.csv"),
    )
    parser.add_argument("--min-mapped-locations", type=int, default=204)
    args = parser.parse_args()
    import_gbd(args.gbd, args.wpp_panel, args.out, args.min_mapped_locations)


if __name__ == "__main__":
    main()
