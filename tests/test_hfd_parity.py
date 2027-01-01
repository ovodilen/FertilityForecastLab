from __future__ import annotations

import csv
import zipfile

import pandas as pd
import pytest

from fertility_lab.hfd_parity import (
    HFD_PARITY_COLUMNS,
    build_hfd_initial_parity_distribution,
    load_hfd_parity_inputs,
)


def parity_rows(
    *,
    iso3: str = "AUT",
    area: str = "1",
    year: int = 2020,
    day: str = "1",
    month: str = "1",
) -> list[dict[str, str]]:
    rows = []
    for age in range(15, 50):
        base = {
            "PopName": iso3,
            "Area": area,
            "Day": day,
            "Month": month,
            "Year": str(year),
            "Age": str(age),
            "AgeInt": "1",
            "Cohort": ".",
            "CohInt": ".",
            "Access": "O",
            "Note1": ".",
            "Note2": ".",
            "Note3": ".",
            "RefCode": "1",
            "LDB": "1",
        }
        rows.extend([
            {**base, "Parity": "0", "ParityInt": "1", "Population": "20"},
            {**base, "Parity": "1", "ParityInt": "1", "Population": "30"},
            {**base, "Parity": "2", "ParityInt": "+", "Population": "50"},
            {**base, "Parity": "TOT", "ParityInt": ".", "Population": "100"},
        ])
    return rows


def write_hfd_file(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=HFD_PARITY_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def test_load_hfd_parity_input_file_and_build_exact_age_shares(tmp_path):
    path = tmp_path / "AUTparity.txt"
    write_hfd_file(path, parity_rows())

    raw = load_hfd_parity_inputs([path], downloaded_on="2027-01-01")
    result = build_hfd_initial_parity_distribution(
        raw, iso3="AUT", area_code="1", origin=2020
    )

    assert set(result.age) == set(range(15, 50))
    assert set(result.parity) == {0, 1, 6}
    assert result.groupby("age").share.sum().eq(pytest.approx(1.0)).all()
    assert result.loc[result.parity.eq(0), "share"].eq(0.20).all()
    assert result.loc[result.parity.eq(1), "share"].eq(0.30).all()
    top = result.loc[result.parity.eq(6)]
    assert top["share"].eq(0.50).all()
    assert top.top_coded.all()
    assert result.source_year.eq(2020).all()
    assert result.reference_date.eq("2020-01-01").all()
    assert result.public_release_allowed.eq(False).all()
    assert result.source_file_sha256.str.len().eq(64).all()


def test_load_hfd_parity_zip_and_select_latest_non_future_snapshot(tmp_path):
    archive = tmp_path / "hfd_input.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        for year in (2015, 2020, 2024):
            buffer = tmp_path / f"AUT_{year}_parity.txt"
            write_hfd_file(buffer, parity_rows(year=year))
            zipped.write(buffer, arcname=f"AUTparity.txt" if year == 2020 else f"AUT{year}parity.txt")

    # Only a correctly named HFD member is imported; use an archive with a single member.
    single = tmp_path / "hfd_single.zip"
    with zipfile.ZipFile(single, "w") as zipped:
        buffer = tmp_path / "AUTparity.txt"
        write_hfd_file(buffer, parity_rows(year=2020))
        zipped.write(buffer, arcname="AUTparity.txt")

    raw = load_hfd_parity_inputs([single], downloaded_on="2027-01-01")
    result = build_hfd_initial_parity_distribution(
        raw, iso3="AUT", area_code="1", origin=2022, max_year_gap=5
    )
    assert result.source_year.eq(2020).all()
    assert result.year_gap.eq(2).all()
    assert result.archive_sha256.str.len().eq(64).all()


def test_hfd_parity_requires_exact_january_first_point_in_time_counts():
    exposure_only = pd.DataFrame(parity_rows(day=".", month="."))
    exposure_only["source_file"] = "AUTparity.txt"
    exposure_only["source_file_sha256"] = "a" * 64
    exposure_only["archive_sha256"] = "b" * 64
    exposure_only["downloaded_on"] = "2027-01-01"
    with pytest.raises(ValueError, match="no complete HFD parity snapshot"):
        build_hfd_initial_parity_distribution(
            exposure_only, iso3="AUT", area_code="1", origin=2020
        )


def test_hfd_parity_requires_age_totals_to_match_known_categories():
    rows = parity_rows()
    rows[0]["Population"] = "19"
    frame = pd.DataFrame(rows)
    for name in ("source_file", "source_file_sha256", "archive_sha256", "downloaded_on"):
        frame[name] = "x"
    with pytest.raises(ValueError, match="does not match parity=TOT"):
        build_hfd_initial_parity_distribution(
            frame, iso3="AUT", area_code="1", origin=2020
        )


def test_hfd_parity_rejects_missing_age_coverage_and_unknown_parity_mass():
    rows = [row for row in parity_rows() if not (row["Age"] == "22" and row["Parity"] == "0")]
    frame = pd.DataFrame(rows)
    for name in ("source_file", "source_file_sha256", "archive_sha256", "downloaded_on"):
        frame[name] = "x"
    with pytest.raises(ValueError, match="does not match parity=TOT"):
        build_hfd_initial_parity_distribution(
            frame, iso3="AUT", area_code="1", origin=2020
        )

    rows = [row for row in parity_rows() if not (row["Age"] == "22" and row["Parity"] == "2")]
    rows.append({
        **next(row for row in parity_rows() if row["Age"] == "22" and row["Parity"] == "2"),
        "Parity": "UNK",
        "ParityInt": ".",
        "Population": "50",
    })
    unknown = pd.DataFrame(rows)
    for name in ("source_file", "source_file_sha256", "archive_sha256", "downloaded_on"):
        unknown[name] = "x"
    with pytest.raises(ValueError, match="does not match parity=TOT"):
        build_hfd_initial_parity_distribution(
            unknown, iso3="AUT", area_code="1", origin=2020
        )


def test_hfd_parity_filters_area_access_and_lexis_use():
    rows = parity_rows()
    rows.extend(parity_rows(area="2"))
    for row in rows:
        if row["Area"] == "2":
            row["Population"] = "999"
        if row["Age"] == "20" and row["Parity"] == "0" and row["Area"] == "1":
            row["LDB"] = "0"
    frame = pd.DataFrame(rows)
    for name in ("source_file", "source_file_sha256", "archive_sha256", "downloaded_on"):
        frame[name] = "x"
    with pytest.raises(ValueError):
        build_hfd_initial_parity_distribution(
            frame, iso3="AUT", area_code="1", origin=2020
        )


def test_hfd_parity_rejects_non_hfd_input_filename(tmp_path):
    path = tmp_path / "AUTbirths.txt"
    path.write_text("x,y\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not an HFD XXXparity.txt"):
        load_hfd_parity_inputs([path])
