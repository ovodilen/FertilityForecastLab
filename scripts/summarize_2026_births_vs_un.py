"""Summarize partial 2026 birth counts against the UN WPP2024 annual baseline."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path


def _optional_int(value: str) -> int | None:
    value = (value or "").strip()
    return int(value) if value else None


def summarize_record(record: dict[str, str]) -> dict[str, str]:
    """Add comparable-period change and an explicitly labelled simple annualization."""
    result = dict(record)
    actual = _optional_int(record.get("actual_births", ""))
    prior_same = _optional_int(record.get("prior_year_same_period_births", ""))
    prior_full = _optional_int(record.get("prior_year_full_year_births", ""))
    un_forecast = _optional_int(record.get("un_wpp2024_medium_births_2026", ""))

    yoy = None
    if actual is not None and prior_same and prior_same > 0:
        yoy = (actual / prior_same - 1.0) * 100.0

    annualized = None
    period_type = record.get("period_type", "")
    if (
        period_type == "calendar_ytd"
        and actual is not None
        and prior_same
        and prior_same > 0
        and prior_full
        and prior_full > 0
    ):
        annualized = actual / prior_same * prior_full

    difference = None
    difference_pct = None
    if annualized is not None and un_forecast is not None and un_forecast > 0:
        difference = annualized - un_forecast
        difference_pct = difference / un_forecast * 100.0

    result["same_period_yoy_change_pct"] = "" if yoy is None else f"{yoy:.3f}"
    result["annualized_2026_births"] = "" if annualized is None else str(round(annualized))
    result["annualized_minus_un_wpp2024_births"] = (
        "" if difference is None else str(round(difference))
    )
    result["annualized_minus_un_wpp2024_pct"] = (
        "" if difference_pct is None else f"{difference_pct:.3f}"
    )
    return result


def summarize_file(input_path: Path, output_path: Path) -> list[dict[str, str]]:
    with input_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames:
            raise ValueError("input CSV has no header")
        rows = [summarize_record(row) for row in reader]

    if not rows:
        raise ValueError("input CSV has no data rows")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0])
    for name in (
        "same_period_yoy_change_pct",
        "annualized_2026_births",
        "annualized_minus_un_wpp2024_births",
        "annualized_minus_un_wpp2024_pct",
    ):
        if name not in fieldnames:
            fieldnames.append(name)
    with output_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/sources/births_2026_partial_vs_wpp2024.csv"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("reports/births-2026-vs-un-wpp2024/initial_snapshot.csv"),
    )
    args = parser.parse_args()
    rows = summarize_file(args.input, args.output)
    annualized = sum(
        int(row["annualized_2026_births"])
        for row in rows
        if row["annualized_2026_births"]
    )
    compared = sum(
        int(row["un_wpp2024_medium_births_2026"])
        for row in rows
        if row["annualized_2026_births"]
        and row["un_wpp2024_medium_births_2026"]
    )
    print(f"Rows: {len(rows)}; annualized country rows: "
          f"{sum(bool(row['annualized_2026_births']) for row in rows)}")
    if compared:
        print(f"Sum of comparable country nowcasts: {annualized:,}; "
              f"corresponding WPP2024 sum: {compared:,}")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
