from __future__ import annotations

import csv
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from fertility_lab.hfd_parity import (
    HFD_PARITY_COLUMNS,
    build_hfd_initial_parity_distribution,
    load_hfd_parity_inputs,
    load_hfd_initial_parity_distribution_file,
    load_hfd_parity_distribution_for_run,
    select_hfd_initial_parity_distribution,
    map_hfd_pop_name_to_iso3,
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
            {**base, "Parity": "6", "ParityInt": "+", "Population": "50"},
            {**base, "Parity": "TOT", "ParityInt": ".", "Population": "100"},
        ])
    return rows


def loaded_like_hfd_input(rows):
    frame = pd.DataFrame(rows)
    frame["source_pop_name"] = frame["PopName"].astype(str).str.upper()
    frame["iso3"] = frame["source_pop_name"]
    frame["area_code"] = frame["Area"].astype(str)
    frame["source_file"] = "AUTparity.txt"
    frame["source_file_sha256"] = "a" * 64
    frame["archive_sha256"] = "b" * 64
    frame["downloaded_on"] = "2027-01-01"
    return frame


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
    assert np.allclose(result.groupby("age").share.sum().to_numpy(), 1.0)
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
            zipped.write(buffer, arcname=f"AUT{year}parity.txt")

    raw = load_hfd_parity_inputs([archive], downloaded_on="2027-01-01")
    result = build_hfd_initial_parity_distribution(
        raw, iso3="AUT", area_code="1", origin=2020
    )
    assert result.source_year.eq(2020).all()
    assert result.year_gap.eq(0).all()
    assert result.archive_sha256.str.len().eq(64).all()


def test_hfd_parity_requires_exact_january_first_point_in_time_counts():
    exposure_only = loaded_like_hfd_input(parity_rows(day=".", month="."))
    with pytest.raises(ValueError, match="no complete HFD parity snapshot"):
        build_hfd_initial_parity_distribution(
            exposure_only, iso3="AUT", area_code="1", origin=2020
        )


def test_hfd_parity_requires_age_totals_to_match_known_categories():
    rows = parity_rows()
    rows[0]["Population"] = "18"
    frame = loaded_like_hfd_input(rows)
    with pytest.raises(ValueError, match="does not match parity=TOT"):
        build_hfd_initial_parity_distribution(
            frame, iso3="AUT", area_code="1", origin=2020
        )


def test_hfd_parity_rejects_missing_parity_mass_and_unknown_parity_mass():
    rows = [row for row in parity_rows() if not (row["Age"] == "22" and row["Parity"] == "0")]
    frame = loaded_like_hfd_input(rows)
    with pytest.raises(ValueError, match="does not match parity=TOT"):
        build_hfd_initial_parity_distribution(
            frame, iso3="AUT", area_code="1", origin=2020
        )

    rows = [row for row in parity_rows() if not (row["Age"] == "22" and row["Parity"] == "6")]
    rows.append({
        **next(row for row in parity_rows() if row["Age"] == "22" and row["Parity"] == "6"),
        "Parity": "UNK",
        "ParityInt": ".",
        "Population": "50",
    })
    unknown = loaded_like_hfd_input(rows)
    with pytest.raises(ValueError, match="does not match parity=TOT"):
        build_hfd_initial_parity_distribution(
            unknown, iso3="AUT", area_code="1", origin=2020
        )


def test_hfd_parity_filters_area_access_and_lexis_use():
    rows = parity_rows()
    rows.extend(parity_rows(area="2"))
    frame = loaded_like_hfd_input(rows)
    for field, rejected_value in (("Access", "R"), ("LDB", "0")):
        rejected = frame.copy()
        rejected.loc[
            rejected["Age"].eq("20") & rejected["Parity"].eq("0")
            & rejected["area_code"].eq("1"),
            field,
        ] = rejected_value
        with pytest.raises(ValueError):
            build_hfd_initial_parity_distribution(
                rejected, iso3="AUT", area_code="1", origin=2020
            )


def test_hfd_parity_rejects_non_hfd_input_filename(tmp_path):
    path = tmp_path / "AUTbirths.txt"
    path.write_text("x,y\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not an HFD XXXparity.txt"):
        load_hfd_parity_inputs([path])


def test_hfd_area_selection_requires_explicit_choice_when_multiple_areas_exist():
    rows = parity_rows(area="1") + parity_rows(area="2")
    frame = loaded_like_hfd_input(rows)

    with pytest.raises(ValueError, match="multiple HFD area codes"):
        select_hfd_initial_parity_distribution(
            frame, iso3="AUT", origin=2020
        )
    selected = select_hfd_initial_parity_distribution(
        frame, iso3="AUT", area_code="2", origin=2020
    )
    assert set(selected.area_code) == {"2"}


def test_local_hfd_distribution_loader_checks_iso3_origin_and_max_parity(tmp_path):
    raw = loaded_like_hfd_input(parity_rows())
    distribution = build_hfd_initial_parity_distribution(
        raw, iso3="AUT", area_code="1", origin=2020, max_parity=6
    )
    path = tmp_path / "AUT_origin-2020_parity.csv"
    distribution.to_csv(path, index=False)

    loaded = load_hfd_initial_parity_distribution_file(
        path, iso3="AUT", origin=2020, max_parity=6
    )
    assert len(loaded) == len(distribution)
    assert load_hfd_parity_distribution_for_run(
        tmp_path, iso3="AUT", origin=2020, max_parity=6
    ) is not None
    assert load_hfd_parity_distribution_for_run(
        tmp_path, iso3="USA", origin=2020, max_parity=6
    ) is None

    with pytest.raises(ValueError, match="different forecast origin"):
        load_hfd_initial_parity_distribution_file(
            path, iso3="AUT", origin=2021, max_parity=6
        )
    with pytest.raises(ValueError, match="different max_parity"):
        load_hfd_initial_parity_distribution_file(
            path, iso3="AUT", origin=2020, max_parity=5
        )


def test_local_hfd_panel_requires_original_popname_provenance(tmp_path):
    raw = loaded_like_hfd_input(parity_rows())
    distribution = build_hfd_initial_parity_distribution(
        raw, iso3="AUT", area_code="1", origin=2020
    )
    path = tmp_path / "AUT_origin-2020_parity.csv"
    distribution.drop(columns=["source_pop_name"]).to_csv(path, index=False)

    with pytest.raises(ValueError, match="source_pop_name"):
        load_hfd_initial_parity_distribution_file(
            path, iso3="AUT", origin=2020, max_parity=6
        )


def test_local_hfd_loader_rejects_inconsistent_source_year_gap(tmp_path):
    raw = loaded_like_hfd_input(parity_rows(year=2020))
    distribution = build_hfd_initial_parity_distribution(
        raw, iso3="AUT", area_code="1", origin=2020
    )
    distribution["year_gap"] = 1
    path = tmp_path / "AUT_origin-2020_parity.csv"
    distribution.to_csv(path, index=False)

    with pytest.raises(ValueError, match="gap is inconsistent"):
        load_hfd_initial_parity_distribution_file(
            path, iso3="AUT", origin=2020, max_parity=6
        )


def test_open_parity_top_code_must_not_start_below_model_cap():
    rows = parity_rows()
    for row in rows:
        if row["Parity"] == "6":
            row["Parity"] = "5"
    frame = loaded_like_hfd_input(rows)

    with pytest.raises(ValueError, match="lower bound 5 is below max_parity 6"):
        build_hfd_initial_parity_distribution(
            frame, iso3="AUT", area_code="1", origin=2020, max_parity=6
        )

    accepted = build_hfd_initial_parity_distribution(
        frame, iso3="AUT", area_code="1", origin=2020, max_parity=5
    )
    assert set(accepted.loc[accepted.top_coded, "parity"]) == {5}
    assert accepted.groupby("age").share.sum().map(lambda value: abs(value - 1.0) < 1e-10).all()


def test_runtime_loader_rejects_non_origin_hfd_distribution(tmp_path):
    rows = loaded_like_hfd_input(parity_rows(year=2018))
    distribution = build_hfd_initial_parity_distribution(
        rows, iso3="AUT", area_code="1", origin=2020, max_year_gap=2
    )
    path = tmp_path / "AUT_origin-2020_parity.csv"
    distribution.to_csv(path, index=False)
    with pytest.raises(ValueError, match="source year must equal"):
        load_hfd_initial_parity_distribution_file(
            path, iso3="AUT", origin=2020, max_parity=6
        )


def test_hfd_pop_name_to_wpp_iso3_mapping_is_explicit():
    raw = loaded_like_hfd_input(parity_rows(iso3="HFD-AUT"))

    mapped = map_hfd_pop_name_to_iso3(
        raw, source_pop_name="HFD-AUT", target_iso3="AUT"
    )

    assert set(mapped.source_pop_name) == {"HFD-AUT"}
    assert set(mapped.iso3) == {"AUT"}
    with pytest.raises(ValueError, match="not present"):
        map_hfd_pop_name_to_iso3(
            raw, source_pop_name="AUT", target_iso3="AUT"
        )
    with pytest.raises(ValueError, match="three-letter WPP ISO3"):
        map_hfd_pop_name_to_iso3(
            raw, source_pop_name="HFD-AUT", target_iso3="AU"
        )


def test_hfd_local_input_directory_is_git_ignored():
    ignore = (Path(__file__).resolve().parents[1] / ".gitignore").read_text(
        encoding="utf-8"
    )
    assert "data/local/hfd/" in ignore
