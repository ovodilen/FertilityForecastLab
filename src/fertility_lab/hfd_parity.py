"""Local-only import and validation of HFD age-parity input data.

HFD XXXparity.txt files are provider input data, not HFD constructed outputs.
They remain subject to the original provider distribution terms and must never
be committed or placed in public workflow artifacts.
"""
from __future__ import annotations

import hashlib
import io
import re
import zipfile
from datetime import date
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd


HFD_PARITY_COLUMNS = [
    "PopName", "Area", "Day", "Month", "Year", "Age", "AgeInt",
    "Cohort", "CohInt", "Parity", "ParityInt", "Population", "Access",
    "Note1", "Note2", "Note3", "RefCode", "LDB",
]
HFD_INPUT_LICENSE = (
    "HFD Input Data: original provider distribution licence; do not republish "
    "or use commercially without explicit permission from the data owner"
)
HFD_SOURCE_ID = "human_fertility_database_input"


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _is_parity_filename(filename: str) -> bool:
    return re.fullmatch(r"[A-Za-z0-9-]+parity\.txt", Path(filename).name, flags=re.IGNORECASE) is not None


def _read_one_parity_file(
    raw: bytes,
    filename: str,
    archive_sha256: str,
    downloaded_on: str,
) -> pd.DataFrame:
    if not _is_parity_filename(filename):
        raise ValueError(f"not an HFD XXXparity.txt file: {filename}")
    frame = pd.read_csv(
        io.BytesIO(raw),
        sep=",",
        skipinitialspace=True,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig",
    )
    frame.columns = [str(column).strip() for column in frame.columns]
    missing = set(HFD_PARITY_COLUMNS) - set(frame.columns)
    if missing:
        raise ValueError(f"{filename} lacks HFD parity columns: {sorted(missing)}")
    frame = frame[HFD_PARITY_COLUMNS].copy()
    frame["source_pop_name"] = frame["PopName"].astype(str).str.strip().str.upper()
    # Identity mapping is only a parser default for in-memory checks. The local
    # import CLI requires an explicit HFD PopName -> WPP ISO3 mapping and rewrites
    # iso3 before building the production parity file.
    frame["iso3"] = frame["source_pop_name"]
    frame["area_code"] = frame["Area"].astype(str).str.strip()
    frame["source_file"] = Path(filename).name
    frame["source_file_sha256"] = _sha256_bytes(raw)
    frame["archive_sha256"] = archive_sha256
    frame["downloaded_on"] = downloaded_on
    frame["source_id"] = HFD_SOURCE_ID
    frame["source_name"] = "Human Fertility Database Input Data"
    frame["license_policy"] = HFD_INPUT_LICENSE
    frame["public_release_allowed"] = False
    return frame


def load_hfd_parity_inputs(
    paths: Iterable[Path],
    *,
    downloaded_on: str | None = None,
) -> pd.DataFrame:
    """Load HFD XXXparity.txt files from individual files or ZIP archives.

    No archive is extracted to disk. The returned data frame is local-only;
    it contains source hashes and provider-licensing metadata.
    """
    downloaded_on = downloaded_on or date.today().isoformat()
    frames: list[pd.DataFrame] = []
    for supplied_path in paths:
        path = Path(supplied_path)
        if not path.is_file():
            raise FileNotFoundError(path)
        path_bytes = path.read_bytes()
        archive_sha = _sha256_bytes(path_bytes)
        if zipfile.is_zipfile(io.BytesIO(path_bytes)):
            with zipfile.ZipFile(io.BytesIO(path_bytes)) as archive:
                members = sorted(
                    name for name in archive.namelist()
                    if not name.endswith("/") and _is_parity_filename(name)
                )
                if not members:
                    raise ValueError(f"{path} contains no HFD XXXparity.txt files")
                for member in members:
                    frames.append(
                        _read_one_parity_file(
                            archive.read(member),
                            Path(member).name,
                            archive_sha,
                            downloaded_on,
                        )
                    )
        else:
            frames.append(
                _read_one_parity_file(
                    path_bytes,
                    path.name,
                    archive_sha,
                    downloaded_on,
                )
            )
    if not frames:
        raise ValueError("provide at least one HFD XXXparity.txt file or ZIP archive")
    result = pd.concat(frames, ignore_index=True)
    return result


def _numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series.replace({".": np.nan, "": np.nan}), errors="coerce")


def _snapshot_for_year(
    rows: pd.DataFrame,
    *,
    iso3: str,
    area_code: str,
    year: int,
    max_parity: int,
    population_tolerance: float,
) -> pd.DataFrame:
    data = rows.loc[
        rows["iso3"].eq(iso3)
        & rows["area_code"].eq(area_code)
        & _numeric(rows["Year"]).eq(year)
        & _numeric(rows["Day"]).eq(1)
        & _numeric(rows["Month"]).eq(1)
        & _numeric(rows["AgeInt"]).eq(1)
        & rows["Cohort"].eq(".")
        & rows["CohInt"].eq(".")
        & rows["Access"].str.upper().eq("O")
        & _numeric(rows["LDB"]).eq(1)
    ].copy()
    if data.empty:
        raise ValueError("no open, HFD-Lexis, single-age 1 January population rows")

    data["age"] = _numeric(data["Age"])
    data["population"] = _numeric(data["Population"])
    data["parity_text"] = data["Parity"].astype(str).str.strip().str.upper()
    data["parity_interval"] = data["ParityInt"].astype(str).str.strip()
    data = data.loc[
        data["age"].between(15, 49)
        & data["population"].notna()
        & data["population"].ge(0)
    ].copy()
    data["age"] = data["age"].astype(int)
    if data.empty:
        raise ValueError("no valid age 15–49 population counts at the selected date")

    output: list[dict] = []
    required_ages = set(range(15, 50))
    available_ages = set(data["age"].unique())
    missing_ages = sorted(required_ages - available_ages)
    if missing_ages:
        raise ValueError(f"missing one-year age rows: {missing_ages}")

    for age, age_rows in data.groupby("age", sort=True):
        total_rows = age_rows.loc[age_rows["parity_text"].eq("TOT")]
        if len(total_rows) != 1:
            raise ValueError(f"age {age} requires exactly one parity=TOT control row")
        total_population = float(total_rows["population"].iloc[0])
        if total_population <= 0:
            raise ValueError(f"age {age} has non-positive total population")

        categories = age_rows.loc[
            ~age_rows["parity_text"].isin({"TOT", "UNK", "CHL", ".", ""})
        ].copy()
        if categories.empty:
            raise ValueError(f"age {age} has no known parity categories")
        categories["parity_lower"] = _numeric(categories["parity_text"])
        if categories["parity_lower"].isna().any():
            raise ValueError(f"age {age} has non-numeric parity categories")
        categories["parity_lower"] = categories["parity_lower"].astype(int)
        if (categories["parity_lower"] < 0).any():
            raise ValueError(f"age {age} has negative parity values")
        if not categories["parity_interval"].isin({"1", "+"}).all():
            raise ValueError(
                f"age {age} contains grouped/ambiguous parity intervals; "
                "only exact single-parity categories and an open top category are accepted"
            )
        categories["top_coded"] = categories["parity_interval"].eq("+")
        if categories["top_coded"].sum() > 1:
            raise ValueError(f"age {age} has multiple open-ended parity categories")
        if categories["top_coded"].any():
            lower_bound = int(categories.loc[categories["top_coded"], "parity_lower"].iloc[0])
            if lower_bound < max_parity:
                raise ValueError(
                    f"age {age} open-ended parity lower bound {lower_bound} is below "
                    f"max_parity {max_parity}; reduce max_parity or provide a compatible top category"
                )
            if (categories.loc[~categories["top_coded"], "parity_lower"] >= lower_bound).any():
                raise ValueError(f"age {age} has overlapping exact and open-ended parity categories")
        if categories["parity_lower"].duplicated().any():
            raise ValueError(f"age {age} has duplicate parity categories")
        known_population = float(categories["population"].sum())
        if not np.isclose(
            known_population,
            total_population,
            rtol=population_tolerance,
            atol=1.0,
        ):
            raise ValueError(
                f"age {age} known parity sum {known_population:g} does not match "
                f"parity=TOT control {total_population:g}; unknown/confidential cells may be present"
            )

        # A published open-ended category (e.g. 5+) is collapsed to the ABM
        # maximum parity to make the top-code assumption explicit and reproducible.
        categories["model_parity"] = np.where(
            categories["top_coded"],
            max_parity,
            np.minimum(categories["parity_lower"], max_parity),
        ).astype(int)
        grouped = categories.groupby("model_parity", as_index=False).agg(
            population=("population", "sum"),
            top_coded=("top_coded", "any"),
        )
        for item in grouped.itertuples(index=False):
            output.append({
                "age": int(age),
                "parity": int(item.model_parity),
                "population": float(item.population),
                "share": float(item.population) / known_population,
                "top_coded": bool(item.top_coded),
            })

    result = pd.DataFrame(output)
    if set(result["age"]) != required_ages:
        raise ValueError("normalized HFD parity distribution is incomplete for ages 15–49")
    if result.duplicated(["age", "parity"]).any():
        raise ValueError("normalized HFD parity distribution contains duplicate age/parity cells")
    totals = result.groupby("age")["share"].sum()
    if not np.allclose(totals.to_numpy(), 1.0, atol=1e-10, rtol=0.0):
        raise ValueError("normalized HFD parity shares do not sum to one by age")
    return result


def map_hfd_pop_name_to_iso3(
    inputs: pd.DataFrame,
    *,
    source_pop_name: str,
    target_iso3: str,
) -> pd.DataFrame:
    """Explicitly map an HFD PopName to a WPP ISO3; never infer territory identity."""
    source_pop_name = source_pop_name.strip().upper()
    target_iso3 = target_iso3.strip().upper()
    if not source_pop_name or not re.fullmatch(r"[A-Z0-9-]{3,12}", source_pop_name):
        raise ValueError("source_pop_name must be an explicit HFD country/area code")
    if not re.fullmatch(r"[A-Z]{3}", target_iso3):
        raise ValueError("target_iso3 must be an explicit three-letter WPP ISO3 code")
    if "source_pop_name" not in inputs:
        raise ValueError("HFD inputs lack source_pop_name provenance")
    selected = inputs.loc[
        inputs["source_pop_name"].astype(str).str.upper().eq(source_pop_name)
    ].copy()
    if selected.empty:
        raise ValueError(f"HFD source PopName {source_pop_name} is not present in the supplied inputs")
    selected["iso3"] = target_iso3
    return selected


def select_hfd_initial_parity_distribution(
    inputs: pd.DataFrame,
    *,
    iso3: str,
    origin: int,
    area_code: str | None = None,
    max_parity: int = 6,
    max_year_gap: int = 0,
    population_tolerance: float = 0.005,
) -> pd.DataFrame | None:
    """Select the best eligible HFD snapshot for one country and forecast origin.

    Returns None only when the country is absent from the supplied HFD inputs.
    Ambiguous area coverage or an unusable/stale snapshot fails closed.
    """
    iso3 = iso3.strip().upper()
    country = inputs.loc[inputs["iso3"].eq(iso3)]
    if country.empty:
        return None
    available_areas = sorted(country["area_code"].astype(str).str.strip().unique().tolist())
    if area_code is None:
        if len(available_areas) != 1:
            raise ValueError(
                f"{iso3} has multiple HFD area codes {available_areas}; "
                "supply an explicit iso3,area_code mapping"
            )
        area_code = available_areas[0]
    else:
        area_code = str(area_code).strip()
        if area_code not in available_areas:
            raise ValueError(
                f"HFD area {area_code!r} is not available for {iso3}; "
                f"available areas: {available_areas}"
            )
    return build_hfd_initial_parity_distribution(
        inputs,
        iso3=iso3,
        area_code=area_code,
        origin=origin,
        max_parity=max_parity,
        max_year_gap=max_year_gap,
        population_tolerance=population_tolerance,
    )


def load_hfd_initial_parity_distribution_file(
    path: Path,
    *,
    iso3: str,
    origin: int,
    max_parity: int = 6,
    max_year_gap: int = 0,
) -> pd.DataFrame:
    """Load a local normalized parity file and verify its country/origin contract."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    frame = pd.read_csv(path)
    required = {
        "iso3", "source_pop_name", "area_code", "forecast_origin", "source_year",
        "reference_date", "year_gap", "age", "parity", "share", "max_parity",
        "public_release_allowed",
    }
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"{path} lacks HFD parity provenance columns: {sorted(missing)}")
    if set(frame["iso3"].astype(str).str.upper()) != {iso3.strip().upper()}:
        raise ValueError(f"{path} does not contain only requested ISO3 {iso3.upper()}")
    if set(pd.to_numeric(frame["forecast_origin"], errors="coerce").dropna().astype(int)) != {int(origin)}:
        raise ValueError(f"{path} was built for a different forecast origin")
    if set(pd.to_numeric(frame["max_parity"], errors="coerce").dropna().astype(int)) != {int(max_parity)}:
        raise ValueError(f"{path} uses a different max_parity than the ABM configuration")
    recorded_origins = pd.to_numeric(frame["forecast_origin"], errors="coerce")
    if recorded_origins.isna().any() or set(recorded_origins.astype(int)) != {int(origin)}:
        raise ValueError(f"{path} was built for a different forecast origin")
    source_years = pd.to_numeric(frame["source_year"], errors="coerce")
    if source_years.isna().any() or set(source_years.astype(int)) != {int(origin)}:
        raise ValueError(f"{path} parity source year must equal forecast origin")
    year_gaps = pd.to_numeric(frame["year_gap"], errors="coerce")
    actual_gaps = int(origin) - source_years.astype(int)
    if (
        year_gaps.isna().any()
        or not np.array_equal(year_gaps.to_numpy(dtype=int), actual_gaps.to_numpy(dtype=int))
        or (year_gaps < 0).any()
        or (year_gaps > max_year_gap).any()
    ):
        raise ValueError(
            f"{path} parity source year gap is inconsistent or exceeds the permitted {max_year_gap} years"
        )
    if frame["public_release_allowed"].astype(str).str.lower().isin({"true", "1"}).any():
        raise ValueError("HFD input-derived parity files must remain local-only")
    return frame


def load_hfd_parity_distribution_for_run(
    directory: Path | None,
    *,
    iso3: str,
    origin: int,
    max_parity: int = 6,
    max_year_gap: int = 0,
) -> pd.DataFrame | None:
    """Load an imported ISO3/origin parity CSV from the local-only HFD directory.

    A missing file means no HFD distribution is available for that country/origin
    and allows the caller's explicitly reported fallback. A present but invalid
    file fails closed.
    """
    if directory is None:
        return None
    path = Path(directory) / f"{iso3.strip().upper()}_origin-{int(origin)}_parity.csv"
    if not path.exists():
        return None
    return load_hfd_initial_parity_distribution_file(
        path,
        iso3=iso3,
        origin=origin,
        max_parity=max_parity,
        max_year_gap=max_year_gap,
    )


def load_hfd_area_map(path: Path) -> dict[str, str]:
    """Read an explicit CSV with iso3,area_code columns for HFD territories."""
    mapping = pd.read_csv(path, dtype=str, keep_default_na=False)
    required = {"iso3", "area_code"}
    if not required.issubset(mapping.columns):
        raise ValueError("HFD area map requires iso3 and area_code columns")
    mapping["iso3"] = mapping["iso3"].str.strip().str.upper()
    mapping["area_code"] = mapping["area_code"].str.strip()
    if (mapping["iso3"] == "").any() or (mapping["area_code"] == "").any():
        raise ValueError("HFD area map contains blank iso3 or area_code values")
    if mapping["iso3"].duplicated().any():
        raise ValueError("HFD area map must contain at most one row per iso3")
    return dict(zip(mapping["iso3"], mapping["area_code"], strict=True))


def build_hfd_initial_parity_distribution(
    inputs: pd.DataFrame,
    *,
    iso3: str,
    area_code: str,
    origin: int,
    max_parity: int = 6,
    max_year_gap: int = 0,
    population_tolerance: float = 0.005,
) -> pd.DataFrame:
    """Build age-specific parity shares from the latest eligible HFD 1 January snapshot.

    The source is accepted only when it is a point-in-time population count,
    one-year ages 15–49, age-classified rather than cohort-classified, publicly
    accessible, included in HFD's Lexis database and has complete parity totals.
    """
    iso3 = iso3.strip().upper()
    area_code = str(area_code).strip()
    if not iso3 or not area_code:
        raise ValueError("iso3 and area_code must be explicit")
    if max_parity < 1 or max_year_gap < 0:
        raise ValueError("max_parity must be positive and max_year_gap non-negative")
    eligible_years = sorted(
        {
            int(value)
            for value in _numeric(inputs.loc[
                inputs["iso3"].eq(iso3) & inputs["area_code"].eq(area_code),
                "Year",
            ]).dropna().unique()
            if int(value) <= origin and origin - int(value) <= max_year_gap
        },
        reverse=True,
    )
    errors = []
    for year in eligible_years:
        try:
            snapshot = _snapshot_for_year(
                inputs,
                iso3=iso3,
                area_code=area_code,
                year=year,
                max_parity=max_parity,
                population_tolerance=population_tolerance,
            )
        except ValueError as error:
            errors.append(f"{year}: {error}")
            continue
        file_names = sorted(inputs.loc[
            inputs["iso3"].eq(iso3) & inputs["area_code"].eq(area_code)
            & _numeric(inputs["Year"]).eq(year), "source_file"
        ].dropna().unique())
        hashes = sorted(inputs.loc[
            inputs["iso3"].eq(iso3) & inputs["area_code"].eq(area_code)
            & _numeric(inputs["Year"]).eq(year), "source_file_sha256"
        ].dropna().unique())
        archive_hashes = sorted(inputs.loc[
            inputs["iso3"].eq(iso3) & inputs["area_code"].eq(area_code)
            & _numeric(inputs["Year"]).eq(year), "archive_sha256"
        ].dropna().unique())
        snapshot["iso3"] = iso3
        snapshot["source_pop_name"] = ";".join(sorted(inputs.loc[
            inputs["iso3"].eq(iso3) & inputs["area_code"].eq(area_code)
            & _numeric(inputs["Year"]).eq(year), "source_pop_name"
        ].dropna().astype(str).unique()))
        snapshot["area_code"] = area_code
        snapshot["source_year"] = year
        snapshot["forecast_origin"] = int(origin)
        snapshot["reference_date"] = f"{year:04d}-01-01"
        snapshot["year_gap"] = origin - year
        snapshot["max_parity"] = max_parity
        snapshot["top_code_policy"] = "open-ended parity bucket collapsed to max_parity"
        snapshot["source_file"] = ";".join(file_names)
        snapshot["source_file_sha256"] = ";".join(hashes)
        snapshot["archive_sha256"] = ";".join(archive_hashes)
        snapshot["downloaded_on"] = ";".join(sorted(inputs.loc[
            inputs["iso3"].eq(iso3) & inputs["area_code"].eq(area_code)
            & _numeric(inputs["Year"]).eq(year), "downloaded_on"
        ].dropna().unique()))
        snapshot["source_id"] = HFD_SOURCE_ID
        snapshot["license_policy"] = HFD_INPUT_LICENSE
        snapshot["public_release_allowed"] = False
        return snapshot[
            [
                "iso3", "source_pop_name", "area_code", "forecast_origin", "source_year", "reference_date", "year_gap",
                "age", "parity", "population", "share", "top_coded",
                "max_parity", "top_code_policy", "source_file",
                "source_file_sha256", "archive_sha256", "downloaded_on",
                "source_id", "license_policy", "public_release_allowed",
            ]
        ].sort_values(["age", "parity"]).reset_index(drop=True)
    detail = "; ".join(errors[-3:]) if errors else "no eligible 1 January snapshots"
    raise ValueError(
        f"no complete HFD parity snapshot for {iso3}/{area_code} at origin {origin} "
        f"within {max_year_gap} years: {detail}"
    )
