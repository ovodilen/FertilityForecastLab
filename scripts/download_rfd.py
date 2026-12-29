#!/usr/bin/env python3
"""Download the openly licensed HSE Russian Fertility Database workbooks.

The files are distributed under CC BY 4.0. Preserve attribution when sharing
the downloaded workbooks or any derived data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import requests

SOURCE_PAGE = "https://demogr.hse.ru/RFD/"
LICENSE = "CC BY 4.0"
AUTHORS = (
    "Elena Churilova, Evgeny Andreev, Pavel Kishenin, "
    "Kirill Chertenkov, Olga Rodina, Vera Sokolova, HSE University"
)
FILES = {
    "period_asfr_by_age_1946_2023.xlsx": (
        "https://demogr.hse.ru/mirror/pubs/share/1124955086",
        "Age-specific fertility rates for the calendar period, including "
        "single-year maternal ages and birth-order breakdowns.",
    ),
    "period_tfr_1946_2023.xlsx": (
        "https://demogr.hse.ru/mirror/pubs/share/1124955104",
        "Period total fertility rates, including breakdowns by birth order.",
    ),
    "period_mean_age_1946_2023.xlsx": (
        "https://demogr.hse.ru/mirror/pubs/share/1124955141",
        "Mean age at birth, including breakdowns by birth order.",
    ),
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, destination: Path) -> None:
    response = requests.get(
        url,
        headers={"User-Agent": "FertilityForecastLab/0.1 (research data import)"},
        timeout=(30, 180),
        allow_redirects=True,
    )
    response.raise_for_status()
    content = response.content
    if not content.startswith(b"PK\x03\x04"):
        raise ValueError(
            f"{url} did not return an XLSX/ZIP payload "
            f"(content-type={response.headers.get('content-type')!r})"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("data/raw/russia_rfd"),
        help="directory for the original HSE workbooks and source manifest",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    manifest = {
        "dataset": "Russian Fertility Database",
        "source_page": SOURCE_PAGE,
        "license": LICENSE,
        "attribution": AUTHORS,
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "files": {},
        "notes": [
            "The database covers Russia within borders as of 17 March 2014.",
            "Some single-year rates for 1956-1958 were interpolated from five-year age groups.",
            "Birth-order rates for 1999-2010 include proportional imputation where registration data were incomplete.",
            "For the ABM primary fertility schedule, use all-birth age-specific rates, not imputed birth-order splits.",
        ],
    }

    for filename, (url, description) in FILES.items():
        destination = args.out / filename
        download(url, destination)
        manifest["files"][filename] = {
            "url": url,
            "description": description,
            "size_bytes": destination.stat().st_size,
            "sha256": sha256_file(destination),
        }
        print(f"{filename}: {destination.stat().st_size:,} bytes")

    (args.out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
