#!/usr/bin/env python3
"""Write a compact, reproducible inventory of the HSE RFD Excel workbooks."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


def cell_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def inspect_workbook(path: Path, preview_rows: int) -> dict[str, Any]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    sheets = []
    for worksheet in workbook.worksheets:
        preview = []
        for row in worksheet.iter_rows(
            min_row=1,
            max_row=min(preview_rows, worksheet.max_row or preview_rows),
            values_only=True,
        ):
            preview.append([cell_value(value) for value in row])
        sheets.append({
            "name": worksheet.title,
            "max_row": worksheet.max_row,
            "max_column": worksheet.max_column,
            "preview": preview,
        })
    workbook.close()
    return {"file": path.name, "sheets": sheets}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("data/raw/russia_rfd"))
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("reports/russia_rfd/workbook_inventory.json"),
    )
    parser.add_argument("--preview-rows", type=int, default=12)
    args = parser.parse_args()

    paths = sorted(args.input_dir.glob("*.xlsx"))
    if not paths:
        raise SystemExit(f"No .xlsx workbooks found in {args.input_dir}")

    report = {
        "workbooks": [inspect_workbook(path, args.preview_rows) for path in paths]
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Inspected {len(paths)} HSE RFD workbooks: {args.out}")


if __name__ == "__main__":
    main()
