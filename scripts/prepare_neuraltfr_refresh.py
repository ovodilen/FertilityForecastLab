#!/usr/bin/env python3
"""Build a leakage-safe NeuralTFR panel with 2024-2025 HFC and national TFR data."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

import pandas as pd

HFC_URL = "https://www.fertilitydata.org/File/GetFile/Zip/HFC_TFRMAB_TOT.zip"
RECENT_YEARS = (2024, 2025)
HFC_COLUMNS = {
    "Country", "Year1", "Year2", "AgeDef", "TFR", "Collection",
    "SourceType", "RefCode", "Note",
}
NOTE_QUALITY_WARNING = re.compile(r"(^|[\s,;])10($|[\s,;])")
NATIONAL_COLUMNS = {
    "country", "iso3", "year", "tfr", "source_name", "source_type",
    "status", "source_url", "published_on", "notes",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_hfc_tfr_archive(path: Path) -> pd.DataFrame:
    """Read HFC pooled TFR/MAB text files; retain calendar-year TFR only."""
    frames = []
    with zipfile.ZipFile(path) as archive:
        candidates = [
            item for item in archive.infolist()
            if not item.is_dir() and Path(item.filename).suffix.lower() in {".txt", ".csv"}
        ]
        for item in candidates:
            raw = archive.read(item)
            try:
                frame = pd.read_csv(io.BytesIO(raw), sep=",", dtype=str, skipinitialspace=True)
            except (UnicodeDecodeError, pd.errors.ParserError):
                continue
            frame.columns = [str(column).strip().lstrip("\ufeff") for column in frame.columns]
            if not HFC_COLUMNS.issubset(frame.columns):
                continue
            frame["source_file"] = Path(item.filename).name
            frames.append(frame)

    if not frames:
        raise ValueError("HFC archive has no readable TFR/MAB table with the expected columns")

    data = pd.concat(frames, ignore_index=True)
    for column in ("Country", "AgeDef", "Collection", "SourceType", "RefCode", "Note"):
        data[column] = data[column].fillna("").astype(str).str.strip()
    data["year1"] = pd.to_numeric(data["Year1"], errors="coerce")
    data["year2"] = pd.to_numeric(data["Year2"], errors="coerce")
    data["tfr"] = pd.to_numeric(data["TFR"], errors="coerce")

    data = data.loc[
        data["AgeDef"].eq("ACY")
        & data["year1"].eq(data["year2"])
        & data["year1"].isin(RECENT_YEARS)
        & data["tfr"].gt(0)
    ].copy()
    if data.empty:
        raise ValueError("HFC archive contains no 2024/2025 calendar-year TFR observations")

    data["year"] = data["year1"].astype(int)
    data["hfc_area_code"] = data["Country"].str.upper()
    if "Vitality" in data.columns:
        data["vitality"] = data["Vitality"].fillna("").astype(str).str.strip()
    else:
        data["vitality"] = ""
    data = data.rename(columns={
        "Collection": "collection",
        "SourceType": "source_type",
        "RefCode": "ref_code",
        "Note": "note",
    })
    columns = [
        "hfc_area_code", "year", "tfr", "collection", "source_type",
        "ref_code", "note", "AgeDef", "vitality", "source_file",
    ]
    data = data[columns].rename(columns={"AgeDef": "age_def"})
    data = data.drop_duplicates(
        ["hfc_area_code", "year", "tfr", "collection", "ref_code"]
    ).sort_values(["hfc_area_code", "year", "collection", "ref_code"])
    return data.reset_index(drop=True)


def build_refresh_panel(
    base_panel: pd.DataFrame,
    wpp_mapping: pd.DataFrame,
    hfc_recent: pd.DataFrame,
    national_tfr: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Append mapped HFC and national observations with provenance and strict cutoff."""
    base_columns = ["name", "id", "id_reg", "id_sreg", "year", "TFR", "source", "dataset"]
    required_base = set(base_columns)
    required_map = {"loc_id", "iso3", "country"}
    if not required_base.issubset(base_panel.columns):
        raise ValueError(f"NeuralTFR input panel lacks {sorted(required_base - set(base_panel.columns))}")
    if not required_map.issubset(wpp_mapping.columns):
        raise ValueError(f"WPP mapping lacks {sorted(required_map - set(wpp_mapping.columns))}")

    base = base_panel[base_columns].copy()
    base["id"] = pd.to_numeric(base["id"], errors="raise").astype(int)
    base["year"] = pd.to_numeric(base["year"], errors="raise").astype(int)
    base["TFR"] = pd.to_numeric(base["TFR"], errors="raise")
    if (base["year"] > 2025).any():
        raise ValueError("Pinned NeuralTFR source panel contains values after the 2025 training cutoff")

    mapping = wpp_mapping[["loc_id", "iso3", "country"]].drop_duplicates().copy()
    mapping["loc_id"] = pd.to_numeric(mapping["loc_id"], errors="raise").astype(int)
    mapping["iso3"] = mapping["iso3"].astype(str).str.strip().str.upper()
    mapping = mapping.loc[mapping["iso3"].ne("")].copy()
    if mapping["iso3"].duplicated().any() or mapping["loc_id"].duplicated().any():
        raise ValueError("WPP location-to-ISO3 mapping is not one-to-one")

    metadata = (
        base.sort_values(["id", "year"])
        .groupby("id", as_index=False)
        .agg(name=("name", "first"), id_reg=("id_reg", "first"), id_sreg=("id_sreg", "first"))
    )
    recent = hfc_recent.merge(
        mapping, left_on="hfc_area_code", right_on="iso3", how="left", validate="many_to_one"
    )
    quality_flag = recent["note"].fillna("").astype(str).str.contains(NOTE_QUALITY_WARNING)
    recent["training_included"] = recent["loc_id"].notna() & ~quality_flag

    # HFC rows stay in a local audit extract; no individual HFC values are published.
    hfc_audit = recent.copy()
    hfc_train = recent.loc[recent["training_included"]].copy()
    hfc_train["id"] = hfc_train["loc_id"].astype(int)
    hfc_train = hfc_train.merge(metadata, on="id", how="left", validate="many_to_one")
    hfc_train["name"] = hfc_train["name"].fillna(hfc_train["country"])
    hfc_train["id_reg"] = hfc_train["id_reg"].fillna(-1)
    hfc_train["id_sreg"] = hfc_train["id_sreg"].fillna(-1)
    hfc_train["source"] = hfc_train.apply(
        lambda row: (
            "HFC:" + str(row["collection"]) + ":" + str(row["source_type"])
            + ":" + str(row["ref_code"]) + ":Note=" + str(row["note"])
        ),
        axis=1,
    )
    hfc_train["dataset"] = "hfc_2026-12-30"
    hfc_added = hfc_train[
        ["name", "id", "id_reg", "id_sreg", "year", "tfr", "source", "dataset"]
    ].rename(columns={"tfr": "TFR"})

    # Supplementary national TFR observations are public annual indicators.
    if national_tfr is None:
        national_tfr = pd.DataFrame(columns=sorted(NATIONAL_COLUMNS))
    missing_national = NATIONAL_COLUMNS - set(national_tfr.columns)
    if missing_national:
        raise ValueError(f"National TFR supplement lacks {sorted(missing_national)}")
    national = national_tfr.copy()
    national["iso3"] = national["iso3"].astype(str).str.strip().str.upper()
    national["year"] = pd.to_numeric(national["year"], errors="raise").astype(int)
    national["tfr"] = pd.to_numeric(national["tfr"], errors="raise")
    if (~national["year"].isin(RECENT_YEARS)).any() or (~national["tfr"].gt(0)).any():
        raise ValueError("National TFR supplement must contain positive annual 2024-2025 observations")
    national = national.merge(
        mapping.rename(columns={"country": "wpp_country"}),
        on="iso3", how="left", validate="many_to_one"
    )
    national["training_included"] = national["loc_id"].notna()
    national["id"] = pd.to_numeric(national["loc_id"], errors="coerce")
    national_train = national.loc[national["training_included"]].copy()
    national_train["id"] = national_train["id"].astype(int)
    national_train = national_train.merge(metadata, on="id", how="left", validate="many_to_one")
    national_train["name"] = national_train["name"].fillna(national_train["country"])
    national_train["id_reg"] = national_train["id_reg"].fillna(-1)
    national_train["id_sreg"] = national_train["id_sreg"].fillna(-1)
    national_train["source"] = national_train.apply(
        lambda row: "NATIONAL:" + str(row["source_name"]) + ":" + str(row["status"]),
        axis=1,
    )
    national_train["dataset"] = "national_tfr_supplement_2026-12-30"
    national_added = national_train[
        ["name", "id", "id_reg", "id_sreg", "year", "tfr", "source", "dataset"]
    ].rename(columns={"tfr": "TFR"})

    # Exact triplets only are deduplicated; differing official estimates remain alternatives.
    keys = ["id", "year", "TFR"]
    base_unique = base.drop_duplicates(keys)
    hfc_unique = hfc_added.drop_duplicates(keys)
    national_unique = national_added.drop_duplicates(keys)
    hfc_new = hfc_unique.merge(base_unique[keys], on=keys, how="left", indicator=True)
    hfc_new_count = int(hfc_new["_merge"].eq("left_only").sum())
    before_national = pd.concat([base_unique, hfc_unique], ignore_index=True).drop_duplicates(keys)
    national_new = national_unique.merge(before_national[keys], on=keys, how="left", indicator=True)
    national_new_count = int(national_new["_merge"].eq("left_only").sum())

    combined = pd.concat([base, hfc_added, national_added], ignore_index=True)
    combined["TFR"] = pd.to_numeric(combined["TFR"], errors="raise")
    combined = combined.drop_duplicates(keys, keep="first")
    combined = combined.sort_values(["id", "year", "source"]).reset_index(drop=True)
    if combined.empty or combined["year"].max() > 2025:
        raise ValueError("Refreshed panel is empty or contains data after 2025")

    hfc_audit["iso3"] = hfc_audit["iso3"].fillna("")
    hfc_audit["loc_id"] = hfc_audit["loc_id"].fillna("")
    audit = {
        "hfc_rows_2024_2025": int(len(hfc_recent)),
        "hfc_area_codes": int(hfc_recent["hfc_area_code"].nunique()),
        "hfc_rows_mapped_to_wpp": int(recent["loc_id"].notna().sum()),
        "hfc_rows_unmapped": int(recent["loc_id"].isna().sum()),
        "hfc_rows_excluded_quality_note_10": int((recent["loc_id"].notna() & quality_flag).sum()),
        "hfc_rows_added_after_exact_deduplication": hfc_new_count,
        "national_tfr_rows_supplied": int(len(national)),
        "national_tfr_rows_mapped_to_wpp": int(national["loc_id"].notna().sum()),
        "national_tfr_rows_unmapped": int(national["loc_id"].isna().sum()),
        "national_tfr_rows_added_after_exact_deduplication": national_new_count,
        "national_tfr_status_counts": {
            str(status): int(count) for status, count in national["status"].value_counts(dropna=False).items()
        },
        "panel_rows_before": int(len(base)),
        "panel_rows_after": int(len(combined)),
        "panel_countries_after": int(combined["id"].nunique()),
        "panel_year_min": int(combined["year"].min()),
        "panel_year_max": int(combined["year"].max()),
        "recent_country_years_after_merge": {
            str(year): int(combined.loc[combined["year"].eq(year), "id"].nunique())
            for year in RECENT_YEARS
        },
        "hfc_rows_by_year": {
            str(year): int(hfc_recent.loc[hfc_recent["year"].eq(year)].shape[0])
            for year in RECENT_YEARS
        },
        "national_tfr_rows_by_year": {
            str(year): int(national.loc[national["year"].eq(year)].shape[0])
            for year in RECENT_YEARS
        },
    }
    return combined, hfc_audit, audit


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-panel", type=Path, required=True)
    parser.add_argument("--wpp-panel", type=Path, required=True)
    parser.add_argument("--hfc-zip", type=Path, required=True)
    parser.add_argument("--national-tfr", type=Path, required=True)
    parser.add_argument("--hfc-out", type=Path, required=True)
    parser.add_argument("--out-panel", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    args = parser.parse_args()

    base = pd.read_csv(args.base_panel)
    wpp = pd.read_csv(args.wpp_panel, usecols=["loc_id", "iso3", "country"])
    hfc = read_hfc_tfr_archive(args.hfc_zip)
    national = pd.read_csv(args.national_tfr)
    panel, hfc_export, audit = build_refresh_panel(base, wpp, hfc, national)

    args.hfc_out.parent.mkdir(parents=True, exist_ok=True)
    args.out_panel.parent.mkdir(parents=True, exist_ok=True)
    args.audit.parent.mkdir(parents=True, exist_ok=True)
    hfc_export.to_csv(args.hfc_out, index=False)
    panel.to_csv(args.out_panel, index=False)
    audit |= {
        "hfc_url": HFC_URL,
        "hfc_zip_sha256": sha256(args.hfc_zip),
        "hfc_downloaded_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "upstream_empirical_panel_sha256": sha256(args.base_panel),
        "wpp_area_mapping_sha256": sha256(args.wpp_panel),
        "national_tfr_supplement_sha256": sha256(args.national_tfr),
        "training_cutoff": 2025,
        "hfc_source_citation": (
            "Human Fertility Collection. Max Planck Institute for Demographic Research "
            "and Vienna Institute of Demography. https://www.fertilitydata.org "
            "(data downloaded on the date recorded in this audit)."
        ),
        "hfc_training_rule": (
            "Female, all birth orders combined, calendar-year TFR (AgeDef=ACY), "
            "Year1=Year2, 2024-2025 only; source type and note codes retained. "
            "HFC note code 10 records are excluded from training."
        ),
        "redistribution_policy": (
            "No raw HFC archive, individual HFC rows or merged training panel are "
            "published; the HFC FAQ requires written permission to republish data rows."
        ),
    }
    args.audit.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
