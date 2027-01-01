#!/usr/bin/env python3
"""Build a local-only, age-specific parity distribution from registered HFD inputs."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from fertility_lab.hfd_parity import (
    load_hfd_parity_inputs,
    map_hfd_pop_name_to_iso3,
    select_hfd_initial_parity_distribution,
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        action="append",
        required=True,
        help="Registered HFD input file or ZIP containing XXXparity.txt; repeat as needed.",
    )
    parser.add_argument("--iso3", required=True, help="target WPP ISO3 code")
    parser.add_argument("--source-pop-name", required=True,
                        help="exact PopName value in the HFD input file; the mapping to --iso3 is explicit")
    parser.add_argument(
        "--area-code",
        default=None,
        help="HFD Area code. Required when the selected country has multiple areas.",
    )
    parser.add_argument("--origin", type=int, required=True)
    parser.add_argument("--max-year-gap", type=int, default=0,
                        help="must be zero for ABM initialization; older snapshots are not carried forward")
    parser.add_argument("--max-parity", type=int, default=6)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--manifest", type=Path, default=None)
    args = parser.parse_args()

    if args.max_year_gap != 0:
        parser.error("--max-year-gap must be 0; stale parity distributions are not used for ABM initialization")
    raw = load_hfd_parity_inputs(args.input)
    try:
        mapped = map_hfd_pop_name_to_iso3(
            raw,
            source_pop_name=args.source_pop_name,
            target_iso3=args.iso3,
        )
    except ValueError as error:
        parser.error(str(error))
    distribution = select_hfd_initial_parity_distribution(
        mapped,
        iso3=args.iso3,
        area_code=args.area_code,
        origin=args.origin,
        max_parity=args.max_parity,
        max_year_gap=args.max_year_gap,
    )
    if distribution is None:
        parser.error(f"no HFD parity input data were supplied for {args.iso3.upper()}")

    area_code = str(distribution.area_code.iloc[0])
    stem = f"{args.iso3.upper()}_origin-{args.origin}_parity"
    output = args.out or Path("data/local/hfd") / f"{stem}.csv"
    manifest_path = args.manifest or output.with_suffix(".manifest.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    distribution.to_csv(output, index=False)

    manifest = {
        "source": "Human Fertility Database Input Data, XXXparity.txt",
        "source_id": "human_fertility_database_input",
        "iso3": args.iso3.upper(),
        "source_pop_name": args.source_pop_name.upper(),
        "area_code": area_code,
        "forecast_origin": args.origin,
        "source_year": int(distribution.source_year.iloc[0]),
        "reference_date": str(distribution.reference_date.iloc[0]),
        "year_gap": int(distribution.year_gap.iloc[0]),
        "max_year_gap": args.max_year_gap,
        "max_parity": args.max_parity,
        "top_code_policy": str(distribution.top_code_policy.iloc[0]),
        "input_archive_sha256": sorted(mapped.archive_sha256.unique().tolist()),
        "input_file_sha256": sorted(mapped.source_file_sha256.unique().tolist()),
        "input_file_names": sorted(mapped.source_file.unique().tolist()),
        "downloaded_on": sorted(mapped.downloaded_on.unique().tolist()),
        "distribution_sha256": sha256(output),
        "distribution_rows": len(distribution),
        "age_coverage": [15, 49],
        "public_release_allowed": False,
        "license_policy": (
            "HFD Input Data inherit original provider distribution terms. "
            "Do not commit, republish or include this file in public workflow artifacts."
        ),
        "interpretation": (
            "Only point-in-time 1 January, one-year age, age-classified, Access=O, "
            "LDB=1 records are used. Parity category sums are checked against age totals. "
            "Open-ended parity categories are collapsed to max_parity. "
            "A country's other ages still use the model's existing initialization fallback."
        ),
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Wrote local HFD initial parity distribution: {output}")
    print(f"Wrote local-only provenance manifest: {manifest_path}")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
