#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

from fertility_lab.fertility_sources import build_local_fertility_database


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import HFD output and HFC fertility ZIP archives to a local-only DuckDB overlay."
    )
    parser.add_argument(
        "--hfd-zip",
        type=Path,
        action="append",
        default=[],
        help="HFD output ZIP downloaded after accepting the HFD user agreement. Repeat for multiple data types; Input Data ZIPs are rejected.",
    )
    parser.add_argument(
        "--hfc-zip",
        type=Path,
        action="append",
        default=[],
        help="HFC standard-format ZIP. Repeat for ASFR, by-order ASFR and TFR/MAB archives.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/local/fertility_sources.duckdb"),
        help="Local-only DuckDB output path.",
    )
    parser.add_argument(
        "--downloaded-on",
        help="ISO date when the source archive was downloaded (default: today).",
    )
    args = parser.parse_args()
    if not args.hfd_zip and not args.hfc_zip:
        parser.error("provide at least one --hfd-zip or --hfc-zip archive")

    manifest = build_local_fertility_database(
        output=args.output,
        hfd_zips=args.hfd_zip,
        hfc_zips=args.hfc_zip,
        downloaded_on=args.downloaded_on,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
