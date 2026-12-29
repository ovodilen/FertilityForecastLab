"""Country-specific, licensed Russian fertility schedules."""
from __future__ import annotations

from pathlib import Path

import pandas as pd


AGES = tuple(range(15, 50))


def load_russia_rfd_asfr(path: Path, origin: int) -> pd.DataFrame:
    """Load HSE all-birth ASFR through an origin and return the ABM long schema.

    The HSE age-15 column is the provider's youngest maternal-age group
    (15 and younger), not a fully isolated single age 15. This provider
    definition is preserved in the source documentation.
    """
    frame = pd.read_csv(path)
    required = {"year", *(f"age_{age}" for age in AGES)}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"HSE RFD ASFR file lacks columns: {missing}")

    frame["year"] = pd.to_numeric(frame["year"], errors="raise").astype(int)
    frame = frame.loc[frame["year"] <= origin].copy()
    if frame.empty or int(frame["year"].max()) != origin:
        raise ValueError(f"HSE RFD ASFR must contain the requested forecast origin {origin}")
    if frame["year"].duplicated().any():
        raise ValueError("HSE RFD ASFR contains duplicate years")

    value_columns = [f"age_{age}" for age in AGES]
    for column in value_columns:
        frame[column] = pd.to_numeric(frame[column], errors="raise")
    values = frame[value_columns].to_numpy(dtype=float)
    if not pd.notna(values).all() or (values < 0).any():
        raise ValueError("HSE RFD ASFR values must be finite and nonnegative")

    result = frame.melt(
        id_vars="year",
        value_vars=value_columns,
        var_name="age",
        value_name="asfr_per_woman_year",
    )
    result["age"] = result["age"].str.removeprefix("age_").astype(int)
    result = result.sort_values(["year", "age"]).reset_index(drop=True)
    return result[["year", "age", "asfr_per_woman_year"]]
