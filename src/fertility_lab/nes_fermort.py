"""Local-only import of the Russian Fertility and Mortality Database (NES).

The provider's terms prohibit publishing or transferring database observations.
Normalized outputs are therefore written only below data/local/russia_nes/.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd


FERTILITY_AGES = tuple(range(15, 56))
MORTALITY_AGES = tuple(range(0, 101))
RATE_SCALE = 1_000_000


def _read_table(path: Path, keys: tuple[str, ...], prefix: str, ages: tuple[int, ...]) -> pd.DataFrame:
    columns = [*keys, *(f"{prefix}{age}" for age in ages)]
    with path.open(encoding="utf-8-sig") as stream:
        first_fields = stream.readline().split()
    has_header = bool(first_fields) and first_fields[0] == "Year"
    frame = pd.read_csv(
        path,
        sep=r"\s+",
        engine="python",
        dtype="string",
        na_values=["."],
        header=0 if has_header else None,
        names=None if has_header else columns,
        encoding="utf-8-sig",
    )
    frame.columns = [str(column).strip().lstrip("\ufeff") for column in frame.columns]
    expected = {*columns}
    missing = sorted(expected - set(frame.columns))
    if missing:
        raise ValueError(f"{path.name} lacks required columns: {missing[:12]}")

    frame = frame.dropna(subset=["Year", "Reg", "Group"]).copy()
    frame["Year"] = pd.to_numeric(frame["Year"], errors="raise").astype(int)
    for column in (f"{prefix}{age}" for age in ages):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
        if (frame[column].dropna() < 0).any():
            raise ValueError(f"{path.name}:{column} contains negative rates")

    if frame.duplicated(list(keys)).any():
        raise ValueError(f"{path.name} contains duplicate records for {keys}")
    if not set(frame["Group"].dropna()).issubset({"T", "U", "R"}):
        raise ValueError(f"{path.name} contains unknown settlement group codes")
    return frame


def _age_label(prefix: str, age: int) -> str:
    if prefix == "Bra":
        if age == 15:
            return "15_and_younger"
        if age == 55:
            return "55_and_older"
    elif age == 100:
        return "100_and_older"
    return str(age)


def import_nes_fertility(path: Path) -> pd.DataFrame:
    """Return NES age-specific fertility rates in births per woman-year.

    The provider stores coefficients per 1,000,000 persons. Bra15 is the
    combined 15-and-younger group; Bra55 is 55 and older. Intermediate
    columns are single maternal ages.
    """
    frame = _read_table(path, ("Year", "Reg", "Group"), "Bra", FERTILITY_AGES)
    columns = [f"Bra{age}" for age in FERTILITY_AGES]
    result = frame.melt(
        id_vars=["Year", "Reg", "Group"],
        value_vars=columns,
        var_name="source_column",
        value_name="rate_per_million",
    )
    result["age_code"] = result["source_column"].str.removeprefix("Bra").astype(int)
    result["age_group"] = result["age_code"].map(lambda age: _age_label("Bra", age))
    result["asfr_per_woman_year"] = result["rate_per_million"] / RATE_SCALE
    result = result.rename(columns={
        "Year": "year",
        "Reg": "region_code",
        "Group": "settlement_group",
    })
    return result[
        [
            "year", "region_code", "settlement_group", "age_code", "age_group",
            "rate_per_million", "asfr_per_woman_year",
        ]
    ].sort_values(["year", "region_code", "settlement_group", "age_code"]).reset_index(drop=True)


def import_nes_mortality(path: Path) -> pd.DataFrame:
    """Return NES age-/sex-specific central death rates per person-year.

    These are central death rates (m_x), not probabilities q_x. Do not feed
    them directly into the ABM WPP qx input without a documented life-table
    conversion and a verified sex/territory mapping.
    """
    frame = _read_table(
        path, ("Year", "Reg", "Group", "Sex"), "Dra", MORTALITY_AGES
    )
    columns = [f"Dra{age}" for age in MORTALITY_AGES]
    result = frame.melt(
        id_vars=["Year", "Reg", "Group", "Sex"],
        value_vars=columns,
        var_name="source_column",
        value_name="rate_per_million",
    )
    result["age_code"] = result["source_column"].str.removeprefix("Dra").astype(int)
    result["age_group"] = result["age_code"].map(lambda age: _age_label("Dra", age))
    result["central_death_rate_per_person_year"] = result["rate_per_million"] / RATE_SCALE
    result = result.rename(columns={
        "Year": "year",
        "Reg": "region_code",
        "Group": "settlement_group",
        "Sex": "sex_code",
    })
    return result[
        [
            "year", "region_code", "settlement_group", "sex_code",
            "age_code", "age_group", "rate_per_million",
            "central_death_rate_per_person_year",
        ]
    ].sort_values(
        ["year", "region_code", "settlement_group", "sex_code", "age_code"]
    ).reset_index(drop=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
