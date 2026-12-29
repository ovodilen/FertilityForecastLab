#!/usr/bin/env python3
"""Normalize locally downloaded NES fertility/mortality files without redistributing them."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from fertility_lab.nes_fermort import (
    import_nes_fertility,
    import_nes_mortality,
    sha256_file,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fertility-file", type=Path, required=True,
                        help="local NES BRa*.txt file downloaded under the provider's terms")
    parser.add_argument("--mortality-file", type=Path, required=True,
                        help="local NES DRa*.txt file downloaded under the provider's terms")
    parser.add_argument("--out-dir", type=Path, default=Path("data/local/russia_nes"),
                        help="local-only output directory (already excluded from Git)")
    args = parser.parse_args()

    fertility = import_nes_fertility(args.fertility_file)
    mortality = import_nes_mortality(args.mortality_file)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    fertility_path = args.out_dir / "nes_fermort_asfr.csv.xz"
    mortality_path = args.out_dir / "nes_fermort_mortality.csv.xz"
    fertility.to_csv(fertility_path, index=False, compression="xz", float_format="%.10g")
    mortality.to_csv(mortality_path, index=False, compression="xz", float_format="%.10g")

    manifest = {
        "dataset": "Russian Fertility and Mortality Database (RusFMD)",
        "provider": "Center for Demographic Research, New Economic School",
        "source_page": "https://www.nes.ru/research-main/research-centers/demogr/demogr-fermort-data",
        "agreement": "https://www.nes.ru/research-main/research-centers/demogr/demogr-fermort-agreement",
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "use_restrictions": [
            "Scientific research use only",
            "No commercial use",
            "Do not publish or transfer source observations, in whole or in part",
        ],
        "inputs": {
            "fertility": {
                "filename": args.fertility_file.name,
                "sha256": sha256_file(args.fertility_file),
                "years": [int(fertility.year.min()), int(fertility.year.max())],
                "rows": len(fertility),
            },
            "mortality": {
                "filename": args.mortality_file.name,
                "sha256": sha256_file(args.mortality_file),
                "years": [int(mortality.year.min()), int(mortality.year.max())],
                "rows": len(mortality),
                "sex_codes": sorted(mortality.sex_code.dropna().astype(str).unique().tolist()),
            },
        },
        "outputs": {
            fertility_path.name: {"rows": len(fertility), "sha256": sha256_file(fertility_path)},
            mortality_path.name: {"rows": len(mortality), "sha256": sha256_file(mortality_path)},
        },
        "interpretation": {
            "fertility_rate": "births per woman-year; source coefficients per 1,000,000 were divided by 1,000,000",
            "mortality_rate": "central death rate m_x per person-year; not q_x",
            "territory": "source region codes preserved; no automatic mapping to WPP ISO3",
            "settlement_groups": "T=total, U=urban, R=rural",
            "sex_codes": "preserved verbatim; no undocumented male/female mapping applied",
        },
    }
    manifest_path = args.out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"NES local import complete: fertility {len(fertility):,} rows "
        f"({fertility.year.min()}–{fertility.year.max()}), mortality "
        f"{len(mortality):,} rows ({mortality.year.min()}–{mortality.year.max()})."
    )
    print(f"Outputs remain local under {args.out_dir}; do not publish them.")


if __name__ == "__main__":
    main()
