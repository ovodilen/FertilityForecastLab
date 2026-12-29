from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook

from scripts.import_rfd_workbooks import AGES, normalize_workbooks


def _write_sheet(path: Path, sheet_name: str, headers: list[str], rows: list[list[object]]) -> None:
    book = Workbook()
    sheet = book.active
    sheet.title = sheet_name
    sheet.append([f"Test {sheet_name} workbook"])
    sheet.append([])
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    book.save(path)


def test_normalize_hse_rfd_workbooks(tmp_path: Path) -> None:
    asfr_path = tmp_path / "period_asfr_by_age_1946_2023.xlsx"
    tfr_path = tmp_path / "period_tfr_1946_2023.xlsx"
    mab_path = tmp_path / "period_mean_age_1946_2023.xlsx"

    asfr_headers = ["Year", *[f"BraOAT{age}" for age in range(15, 56)]]
    asfr_values = [0.01] * len(AGES)
    asfr_values.extend([0.0] * (41 - len(AGES)))
    _write_sheet(
        asfr_path,
        "ASFR",
        asfr_headers,
        [[year, *asfr_values] for year in range(1946, 2024)],
    )
    _write_sheet(
        tfr_path,
        "TFR",
        ["Year", "TFR", "TFR1", "TFR2", "TFR3", "TFR4", "TFR5"],
        [[year, 0.35, 0.1, 0.1, 0.1, 0.03, 0.02] for year in range(1946, 2024)],
    )
    _write_sheet(
        mab_path,
        "MAB",
        ["Year", "MAB", "MAB1", "MAB2", "MAB3", "MAB4", "MAB5+"],
        [[year, 28.0, 25.0, 28.0, 31.0, 34.0, 37.0] for year in range(1946, 2024)],
    )

    asfr, period = normalize_workbooks(asfr_path, tfr_path, mab_path)

    assert len(asfr) == 78
    assert list(asfr.columns[1:]) == [f"age_{age}" for age in AGES]
    assert asfr.iloc[-1]["age_15"] == 0.01
    assert len(period) == 78
    assert period.iloc[-1]["tfr"] == 0.35
    assert period.iloc[-1]["mean_age_order_5plus"] == 37.0
