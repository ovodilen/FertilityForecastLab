"""Local-only importers for HFD and HFC fertility output archives.

The public demographic Release intentionally excludes these archives. HFD
constructed outputs and HFC pooled/single-source outputs retain their native
provenance and licensing metadata in a separate local DuckDB overlay.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from datetime import date
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd


FERTILITY_COLUMNS = [
    "source_id",
    "source_name",
    "source_file",
    "source_release",
    "archive_sha256",
    "license_policy",
    "public_release_allowed",
    "iso3",
    "area_code",
    "location_name",
    "access_type",
    "previous_birth",
    "duration_interval",
    "parity",
    "parity_interval",
    "sex",
    "year",
    "year_start",
    "year_end",
    "age",
    "age_int",
    "age_definition",
    "age_scale",
    "dataset_variant",
    "birth_order_scope",
    "birth_cohort",
    "cohort_int",
    "birth_order",
    "birth_order_interval",
    "lexis_shape",
    "region",
    "urban",
    "origin",
    "vitality",
    "measure_family",
    "indicator_code",
    "value",
    "unit",
    "collection",
    "source_type",
    "ref_code",
    "note_code",
    "split_method",
    "observation_status",
    "feature_role",
    "dimensions_json",
]

HFD_MEASURE_TOKENS = (
    "totbirths",
    "parityexp",
    "adjtfr",
    "sdmab",
    "pmab",
    "ftables",
    "casfr",
    "patfr",
    "births",
    "expos",
    "asfr",
    "ccfr",
    "cfr",
    "ppr",
    "tfr",
    "mab",
    "cbr",
)
HFD_DIMENSION_COLUMNS = {
    "country", "iso", "iso3", "popname", "area", "year", "yearreg",
    "year1", "year2", "age", "ageint", "cohort", "cohint",
    "birthorder", "orderint", "prevbirth", "durint", "lexis",
    "parity", "parityint", "vital", "vitality", "access",
    "note1", "note2", "note3", "refcode", "ldb", "day", "month",
}
HFC_VALUE_PREFIXES = ("asfr", "cpfr", "tfr", "mab")
HFC_DIMENSION_COLUMNS = {
    "country", "region", "urban", "origin", "year1", "year2",
    "age", "ageint", "agedef", "vitality", "collection",
    "sourcetype", "refcode", "note", "split",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _clean(value: object) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    if not text or text == "." or text.casefold() in {"nan", "none"}:
        return None
    return text


def _find_column(columns: Iterable[str], *names: str) -> str | None:
    lookup = {str(column).strip().casefold(): str(column) for column in columns}
    for name in names:
        if name.casefold() in lookup:
            return lookup[name.casefold()]
    return None


def _numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series.replace({".": np.nan, "": np.nan}), errors="coerce")


def _year_fields(frame: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series]:
    start_col = _find_column(frame.columns, "Year", "Year1", "Period")
    end_col = _find_column(frame.columns, "Year2")
    if start_col is None:
        empty = pd.Series(pd.NA, index=frame.index, dtype="Int64")
        return empty, empty.copy(), empty.copy()
    start = _numeric(frame[start_col]).round().astype("Int64")
    end = _numeric(frame[end_col]).round().astype("Int64") if end_col else start.copy()
    year = start.where(start.eq(end), pd.NA).astype("Int64")
    return year, start, end


def _normalise_birth_order(value: object, metric: str | None = None) -> str | None:
    text = _clean(value)
    if text:
        return text
    token = (metric or "").upper()
    match = re.search(r"(?:ASFR|CPFR|TFR|MAB)(\d+P?)$", token)
    return match.group(1) if match else None


def _unit_for_measure(family: str, column: str, source_id: str) -> str:
    token = (family + "_" + column).casefold()
    if "mab" in token or "sdmab" in token:
        return "years"
    if "cbr" in token:
        return "births_per_1000_persons"
    if "tfr" in token or "cpfr" in token or "cfr" in token or "patfr" in token:
        return "children_per_woman"
    if "ppr" in token:
        return "probability"
    if "birth" in token:
        return "births"
    if "expos" in token or "parityexp" in token:
        return "person_years"
    if "asfr" in token:
        return "births_per_woman_year"
    return "as_published"


def _family_name(filename_measure: str, value_column: str) -> str:
    metric = value_column.strip().upper()
    if metric:
        for prefix in ("ASFR", "CPFR", "TFR", "MAB", "SDMAB", "PPR", "CFR", "CBR", "PATFR"):
            if metric.startswith(prefix):
                return prefix.casefold()
    return filename_measure.casefold()


def _extra_dimensions_json(
    frame: pd.DataFrame,
    dimension_columns: list[str],
    known_dimensions: set[str],
) -> pd.Series:
    """Serialize only unmodeled dimensions; common source fields live in columns."""
    extras = [
        column for column in dimension_columns
        if column.strip().casefold() not in known_dimensions
    ]
    if not extras:
        return pd.Series("{}", index=frame.index, dtype="string")
    records = frame[extras].to_dict(orient="records")
    return pd.Series(
        [
            json.dumps(
                {key: _clean(value) for key, value in row.items()},
                ensure_ascii=False,
                default=str,
            )
            for row in records
        ],
        index=frame.index,
        dtype="string",
    )


def _hfd_filename(name: str) -> tuple[str, str, str] | None:
    """Return location code, measure token and Lexis/order suffix for HFD output files."""
    stem = Path(name).stem
    folded = stem.casefold()
    for token in sorted(HFD_MEASURE_TOKENS, key=len, reverse=True):
        index = folded.find(token)
        if index < 0:
            continue
        location = stem[:index].rstrip("_").upper()
        suffix = stem[index + len(token):]
        # A nonempty suffix identifies an HFD output table (TR/RR/VV/VH/BO).
        # Files such as AUTbirths.txt belong to the restricted Input Data layer.
        if not suffix or not re.fullmatch(r"(?:TR|RR|VV|VH)?(?:bo)?", suffix, flags=re.IGNORECASE):
            continue
        return location, token, suffix.upper()
    return None


def _is_numeric_column(frame: pd.DataFrame, column: str) -> bool:
    if column.casefold() in HFD_DIMENSION_COLUMNS:
        return False
    return _numeric(frame[column]).notna().any()


def _normalise_hfd_file(
    raw: bytes,
    filename: str,
    archive_sha256: str,
    downloaded_on: str,
) -> pd.DataFrame:
    parsed_name = _hfd_filename(filename)
    if parsed_name is None:
        return pd.DataFrame(columns=FERTILITY_COLUMNS)
    location, filename_measure, suffix = parsed_name

    # HFD output files have two metadata lines followed by a space-delimited header.
    frame = pd.read_csv(
        io.BytesIO(raw),
        sep=r"\s+",
        skiprows=2,
        na_values=["."],
        dtype=str,
        engine="python",
    )
    if frame.empty:
        return pd.DataFrame(columns=FERTILITY_COLUMNS)

    country_col = _find_column(frame.columns, "Country", "ISO", "ISO3")
    location_name_col = _find_column(frame.columns, "PopName")
    if country_col is None and not location:
        return pd.DataFrame(columns=FERTILITY_COLUMNS)

    value_columns = [column for column in frame.columns if _is_numeric_column(frame, column)]
    if not value_columns:
        return pd.DataFrame(columns=FERTILITY_COLUMNS)

    dimensions = [column for column in frame.columns if column not in value_columns]
    long = frame.melt(
        id_vars=dimensions,
        value_vars=value_columns,
        var_name="value_column",
        value_name="value",
    )
    long["value"] = _numeric(long["value"])
    long = long.dropna(subset=["value"]).copy()
    if long.empty:
        return pd.DataFrame(columns=FERTILITY_COLUMNS)

    long["iso3"] = (
        long[country_col].fillna(location).astype(str).str.upper()
        if country_col else location
    )
    year, year_start, year_end = _year_fields(long)
    age_col = _find_column(long.columns, "Age")
    age_int_col = _find_column(long.columns, "AgeInt")
    cohort_col = _find_column(long.columns, "Cohort", "BirthCohort")
    cohort_int_col = _find_column(long.columns, "CohInt")
    order_col = _find_column(long.columns, "BirthOrder", "Order")
    order_int_col = _find_column(long.columns, "OrderInt")
    previous_birth_col = _find_column(long.columns, "PrevBirth")
    duration_col = _find_column(long.columns, "DurInt")
    parity_col = _find_column(long.columns, "Parity")
    parity_int_col = _find_column(long.columns, "ParityInt")
    access_col = _find_column(long.columns, "Access")
    area_col = _find_column(long.columns, "Area")
    lex_col = _find_column(long.columns, "Lexis")
    vital_col = _find_column(long.columns, "Vital", "Vitality")
    ref_col = _find_column(long.columns, "RefCode")
    note_cols = [column for column in long.columns if column.casefold() in {"note1", "note2", "note3"}]
    long["year"] = year
    long["year_start"] = year_start
    long["year_end"] = year_end
    long["age"] = long[age_col].map(_clean) if age_col else None
    long["age_int"] = long[age_int_col].map(_clean) if age_int_col else None
    long["birth_cohort"] = long[cohort_col].map(_clean) if cohort_col else None
    long["cohort_int"] = long[cohort_int_col].map(_clean) if cohort_int_col else None
    long["birth_order"] = long[order_col].map(_clean) if order_col else None
    long["birth_order_interval"] = long[order_int_col].map(_clean) if order_int_col else None
    long["area_code"] = long[area_col].map(_clean) if area_col else long["iso3"]
    long["location_name"] = long[location_name_col].map(_clean) if location_name_col else None
    long["access_type"] = long[access_col].map(_clean) if access_col else None
    long["previous_birth"] = long[previous_birth_col].map(_clean) if previous_birth_col else None
    long["duration_interval"] = long[duration_col].map(_clean) if duration_col else None
    long["parity"] = long[parity_col].map(_clean) if parity_col else None
    long["parity_interval"] = long[parity_int_col].map(_clean) if parity_int_col else None
    long["lexis_shape"] = long[lex_col].map(_clean) if lex_col else suffix
    long["vitality"] = long[vital_col].map(_clean) if vital_col else None
    long["ref_code"] = long[ref_col].map(_clean) if ref_col else None
    long["note_code"] = long[note_cols].astype("string").agg("|".join, axis=1) if note_cols else None
    long["measure_family"] = long["value_column"].map(lambda col: _family_name(filename_measure, col))
    long["indicator_code"] = (
        "hfd_" + long["measure_family"] + "_" + long["value_column"].str.casefold()
    )
    long["unit"] = [
        _unit_for_measure(family, col, "human_fertility_database")
        for family, col in zip(long["measure_family"], long["value_column"])
    ]
    long["source_id"] = "human_fertility_database"
    long["source_name"] = "Human Fertility Database"
    long["source_file"] = filename
    long["source_release"] = f"HFD output archive downloaded {downloaded_on}"
    long["archive_sha256"] = archive_sha256
    long["license_policy"] = "CC BY 4.0 for constructed HFD outputs; provider licences govern input data"
    long["public_release_allowed"] = False
    long["sex"] = "female"
    long["age_definition"] = "HFD age at beginning of calendar year"
    long["age_scale"] = "HFD standardized age"
    long["dataset_variant"] = "HFD constructed output"
    long["birth_order_scope"] = "by_order" if suffix.endswith("BO") else "all_orders_combined"
    long["region"] = None
    long["urban"] = None
    long["origin"] = None
    long["collection"] = None
    long["source_type"] = None
    long["split_method"] = None
    long["observation_status"] = "hfd_constructed_estimate"
    long["feature_role"] = np.where(
        long["measure_family"].isin(["expos", "parityexp"]),
        "predictor",
        "target_proxy",
    )
    long["dimensions_json"] = _extra_dimensions_json(
        long, dimensions, HFD_DIMENSION_COLUMNS
    )
    return long.reindex(columns=FERTILITY_COLUMNS)


def _hfc_filename(name: str) -> tuple[str, bool, str, str, str, str] | None:
    stem = Path(name).stem
    folded = stem.casefold()
    sex = "male" if folded.startswith("m_") else "female"
    clean = stem[2:] if sex == "male" else stem
    token_match = re.search(r"_(ASFR|TFRMAB)", clean, flags=re.IGNORECASE)
    if token_match:
        location = clean[:token_match.start()].upper()
        rest = clean[token_match.start() + 1:].upper()
        parts = rest.split("_")
        family = parts[0]
        variant = parts[1] if len(parts) > 1 else "UNKNOWN"
        order_specific = variant == "BO"
        if "STAND" in family:
            age_scale = "standardized"
        elif family.startswith("ASFR"):
            age_scale = "original"
        else:
            age_scale = "not_applicable"
        # SourceType in each HFC record is authoritative; do not infer pooling
        # from a standardized/pooled-looking filename.
        source_variant = "official_archive"
        return location, order_specific, family.casefold(), sex, age_scale, source_variant

    # HFC original-age-scale ASFR archives use source-specific names such as
    # AUT_01_TOT and AUT_01_BO. The source reference is also retained in
    # source_file and the row's RefCode/SourceType metadata.
    source_match = re.fullmatch(
        r"(?P<country>[A-Z0-9-]+)_(?P<reference>[A-Z0-9.-]+)_(?P<scope>TOT|BO)",
        clean,
        flags=re.IGNORECASE,
    )
    if source_match:
        return (
            source_match.group("country").upper(),
            source_match.group("scope").upper() == "BO",
            "asfr_source_specific",
            sex,
            "original",
            "source_specific",
        )
    return None


def _hfc_value_columns(frame: pd.DataFrame) -> list[str]:
    return [
        column for column in frame.columns
        if column.strip().casefold().startswith(HFC_VALUE_PREFIXES)
    ]


def _normalise_hfc_file(
    raw: bytes,
    filename: str,
    archive_sha256: str,
    downloaded_on: str,
) -> pd.DataFrame:
    parsed_name = _hfc_filename(filename)
    if parsed_name is None:
        return pd.DataFrame(columns=FERTILITY_COLUMNS)
    location, order_specific, filename_family, sex, age_scale, source_variant = parsed_name

    frame = pd.read_csv(
        io.BytesIO(raw),
        sep=",",
        skipinitialspace=True,
        na_values=["."],
        dtype=str,
    )
    if frame.empty:
        return pd.DataFrame(columns=FERTILITY_COLUMNS)
    value_columns = _hfc_value_columns(frame)
    if not value_columns:
        return pd.DataFrame(columns=FERTILITY_COLUMNS)

    dimensions = [column for column in frame.columns if column not in value_columns]
    long = frame.melt(
        id_vars=dimensions,
        value_vars=value_columns,
        var_name="value_column",
        value_name="value",
    )
    long["value"] = _numeric(long["value"])
    long = long.dropna(subset=["value"]).copy()
    if long.empty:
        return pd.DataFrame(columns=FERTILITY_COLUMNS)

    country_col = _find_column(long.columns, "Country")
    if country_col:
        long["iso3"] = long[country_col].fillna(location).astype(str).str.upper()
    else:
        long["iso3"] = location
    year, year_start, year_end = _year_fields(long)
    age_col = _find_column(long.columns, "Age")
    age_int_col = _find_column(long.columns, "AgeInt")
    age_def_col = _find_column(long.columns, "AgeDef")
    order_match = long["value_column"].str.extract(r"(?:ASFR|CPFR|TFR|MAB)(\d+P?)$", expand=False)
    long["year"] = year
    long["year_start"] = year_start
    long["year_end"] = year_end
    long["age"] = long[age_col].map(_clean) if age_col else None
    long["age_int"] = long[age_int_col].map(_clean) if age_int_col else None
    long["age_definition"] = long[age_def_col].map(_clean) if age_def_col else None
    long["birth_order"] = order_match.map(_clean)
    long["measure_family"] = long["value_column"].str.extract(r"^(ASFR|CPFR|TFR|MAB)", expand=False).str.casefold()
    long["indicator_code"] = (
        "hfc_" + long["measure_family"] + "_" + long["value_column"].str.casefold()
    )
    long["age_scale"] = age_scale
    long["dataset_variant"] = source_variant
    long["birth_order_scope"] = np.where(
        long["birth_order"].notna(), "by_order", "all_orders_combined"
    )
    long["birth_cohort"] = None
    long["cohort_int"] = None
    long["birth_order_interval"] = None
    region_col = _find_column(long.columns, "Region")
    long["region"] = long[region_col].map(_clean) if region_col else None
    long["area_code"] = long["region"].fillna(long["iso3"]) if region_col else long["iso3"]
    long["location_name"] = None
    long["access_type"] = None
    long["previous_birth"] = None
    long["duration_interval"] = None
    long["parity"] = None
    long["parity_interval"] = None
    urban_col = _find_column(long.columns, "Urban")
    origin_col = _find_column(long.columns, "Origin")
    vitality_col = _find_column(long.columns, "Vitality")
    collection_col = _find_column(long.columns, "Collection")
    type_col = _find_column(long.columns, "SourceType")
    ref_col = _find_column(long.columns, "RefCode")
    note_col = _find_column(long.columns, "Note")
    split_col = _find_column(long.columns, "Split")
    long["urban"] = long[urban_col].map(_clean) if urban_col else None
    long["origin"] = long[origin_col].map(_clean) if origin_col else None
    long["vitality"] = long[vitality_col].map(_clean) if vitality_col else None
    long["collection"] = long[collection_col].map(_clean) if collection_col else None
    long["source_type"] = long[type_col].map(_clean) if type_col else None
    long["ref_code"] = long[ref_col].map(_clean) if ref_col else None
    long["note_code"] = long[note_col].map(_clean) if note_col else None
    long["split_method"] = long[split_col].map(_clean) if split_col else None
    long["unit"] = "as_published"
    long.loc[long["measure_family"].isin(["tfr", "cpfr"]), "unit"] = "children_per_woman"
    long.loc[long["measure_family"] == "mab", "unit"] = "years"
    long["source_id"] = "human_fertility_collection"
    long["source_name"] = "Human Fertility Collection"
    long["source_file"] = filename
    long["source_release"] = f"HFC archive downloaded {downloaded_on}; {filename_family}"
    long["archive_sha256"] = archive_sha256
    long["license_policy"] = "Local use permitted with attribution; written permission required before republication"
    long["public_release_allowed"] = False
    long["sex"] = sex
    long["observation_status"] = "hfc_pooled_or_single_source_estimate"
    long["feature_role"] = "target_proxy"
    long["dimensions_json"] = _extra_dimensions_json(
        long, dimensions, HFC_DIMENSION_COLUMNS
    )
    return long.reindex(columns=FERTILITY_COLUMNS)


def load_fertility_archives(
    *,
    hfd_zips: Iterable[Path] = (),
    hfc_zips: Iterable[Path] = (),
    downloaded_on: str | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse HFD output ZIP and HFC standardized ZIP archives to a long local panel."""
    downloaded_on = downloaded_on or date.today().isoformat()
    panels: list[pd.DataFrame] = []
    manifests: list[dict] = []

    archives: list[tuple[str, Path]] = []
    archives.extend(("human_fertility_database", Path(path)) for path in hfd_zips)
    archives.extend(("human_fertility_collection", Path(path)) for path in hfc_zips)

    for source_id, path in archives:
        archive_sha = sha256_file(path)
        source_rows = []
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if info.is_dir() or info.filename.startswith("__MACOSX/"):
                    continue
                suffix = Path(info.filename).suffix.casefold()
                if suffix not in {".txt", ".csv"}:
                    continue
                raw = archive.read(info.filename)
                if source_id == "human_fertility_database":
                    frame = _normalise_hfd_file(raw, info.filename, archive_sha, downloaded_on)
                else:
                    frame = _normalise_hfc_file(raw, info.filename, archive_sha, downloaded_on)
                if not frame.empty:
                    panels.append(frame)
                    source_rows.append({
                        "source_id": source_id,
                        "archive_file": info.filename,
                        "records": int(len(frame)),
                        "sha256": _sha256_bytes(raw),
                    })
        if not source_rows:
            member_names = []
            with zipfile.ZipFile(path) as archive:
                member_names = [
                    name for name in archive.namelist()
                    if not name.endswith("/") and not name.startswith("__MACOSX/")
                ][:20]
            raise ValueError(
                f"No supported {source_id} output tables found in {path.name}. "
                f"Sample archive members: {member_names}"
            )
        manifests.append({
            "source_id": source_id,
            "archive_name": path.name,
            "archive_sha256": archive_sha,
            "downloaded_on": downloaded_on,
            "files": source_rows,
            "public_release_allowed": False,
        })

    if not panels:
        raise ValueError("Provide at least one HFD or HFC ZIP archive")
    observations = pd.concat(panels, ignore_index=True)
    observations["value"] = pd.to_numeric(observations["value"], errors="raise").astype("float64")
    observations = observations.drop_duplicates(
        subset=FERTILITY_COLUMNS
    ).reset_index(drop=True)
    return observations.reindex(columns=FERTILITY_COLUMNS), pd.DataFrame(manifests)


def build_local_fertility_database(
    *,
    output: Path = Path("data/local/fertility_sources.duckdb"),
    hfd_zips: Iterable[Path] = (),
    hfc_zips: Iterable[Path] = (),
    downloaded_on: str | None = None,
) -> dict:
    """Build a local-only fertility-source DuckDB. It is never included in the public Release."""
    import duckdb

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    observations, manifests = load_fertility_archives(
        hfd_zips=hfd_zips,
        hfc_zips=hfc_zips,
        downloaded_on=downloaded_on,
    )
    source_catalog = pd.DataFrame([
        {
            "source_id": "human_fertility_database",
            "source_name": "Human Fertility Database",
            "license_policy": "CC BY 4.0 for constructed output data; underlying input data retain provider licences",
            "access_mode": "registered download",
            "public_release_allowed": False,
            "official_url": "https://www.humanfertility.org/",
        },
        {
            "source_id": "human_fertility_collection",
            "source_name": "Human Fertility Collection",
            "license_policy": "Local work use with attribution; written permission required before republication",
            "access_mode": "public download",
            "public_release_allowed": False,
            "official_url": "https://www.fertilitydata.org/",
        },
    ])
    connection = duckdb.connect(str(output))
    try:
        for table_name, frame in (
            ("fertility_observations", observations),
            ("source_manifest", manifests),
            ("source_catalog", source_catalog),
        ):
            connection.register("_incoming", frame)
            connection.execute(f"CREATE OR REPLACE TABLE {table_name} AS SELECT * FROM _incoming")
            connection.unregister("_incoming")
        counts = {
            "observations": connection.execute(
                "SELECT COUNT(*) FROM fertility_observations"
            ).fetchone()[0],
            "sources": connection.execute(
                "SELECT COUNT(DISTINCT source_id) FROM fertility_observations"
            ).fetchone()[0],
            "countries": connection.execute(
                "SELECT COUNT(DISTINCT iso3) FROM fertility_observations"
            ).fetchone()[0],
            "indicators": connection.execute(
                "SELECT COUNT(DISTINCT indicator_code) FROM fertility_observations"
            ).fetchone()[0],
        }
    finally:
        connection.close()
    manifest = {
        "database": str(output),
        "schema_version": "1.0.0",
        "downloaded_on": downloaded_on or date.today().isoformat(),
        "counts": counts,
        "public_release_allowed": False,
        "database_sha256": sha256_file(output),
        "source_archives": manifests.to_dict(orient="records"),
    }
    output.with_suffix(".manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    return manifest
