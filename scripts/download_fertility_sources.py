#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import zipfile
import time
from datetime import datetime, timezone
from pathlib import Path

import requests


HFC_ARCHIVES = {
    "asfr-standard-total": "https://www.fertilitydata.org/File/GetFile/Zip/HFC_ASFRstand_TOT.zip",
    "asfr-standard-birth-order": "https://www.fertilitydata.org/File/GetFile/Zip/HFC_ASFRstand_BO.zip",
    "asfr-standard-male": "https://www.fertilitydata.org/File/GetFile/Zip/m_HFC_ASFRstand_TOT.zip",
    "asfr-original-total": "https://www.fertilitydata.org/File/GetFile/Zip/HFC_ASFR_TOT.zip",
    "asfr-original-birth-order": "https://www.fertilitydata.org/File/GetFile/Zip/HFC_ASFR_BO.zip",
    "asfr-original-male": "https://www.fertilitydata.org/File/GetFile/Zip/m_HFC_ASFR_TOT.zip",
    "tfr-mab-total": "https://www.fertilitydata.org/File/GetFile/Zip/HFC_TFRMAB_TOT.zip",
    "tfr-mab-birth-order": "https://www.fertilitydata.org/File/GetFile/Zip/HFC_TFRMAB_BO.zip",
    "tfr-mab-male": "https://www.fertilitydata.org/File/GetFile/Zip/m_HFC_TFRMAB_TOT.zip",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def download_archive(
    key: str, url: str, output_dir: Path, timeout: int, retries: int,
    refresh: bool = False,
) -> dict:
    filename = url.rsplit("/", 1)[-1]
    destination = output_dir / filename
    reused_cache = destination.exists() and zipfile.is_zipfile(destination) and not refresh
    if destination.exists() and not reused_cache:
        destination.unlink()
    if not reused_cache:
        temporary = destination.with_suffix(destination.suffix + ".part")
        last_error = None
        for attempt in range(retries):
            try:
                response = requests.get(
                    url,
                    headers={"User-Agent": "FertilityForecastLab/1.0 (HFC local research import)"},
                    timeout=(min(20, timeout), timeout),
                )
                response.raise_for_status()
                temporary.write_bytes(response.content)
                if not zipfile.is_zipfile(temporary):
                    raise ValueError(f"Downloaded response for {key} is not a ZIP archive")
                temporary.replace(destination)
                last_error = None
                break
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
                temporary.unlink(missing_ok=True)
                if attempt + 1 < retries:
                    time.sleep(2 ** attempt)
        if last_error is not None:
            raise last_error
    if not zipfile.is_zipfile(destination):
        raise ValueError(f"{destination} is not a valid ZIP archive")
    return {
        "key": key,
        "source_id": "human_fertility_collection",
        "url": url,
        "file": str(destination),
        "bytes": destination.stat().st_size,
        "sha256": sha256_file(destination),
        "reused_cache": reused_cache,
        "public_release_allowed": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download official HFC ZIP archives to the local-only data directory."
    )
    parser.add_argument("--all-hfc", action="store_true", help="Download all nine HFC archives.")
    parser.add_argument(
        "--archive",
        choices=sorted(HFC_ARCHIVES),
        action="append",
        default=[],
        help="Download one HFC archive key. Repeat to select more than one.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/local/hfc"),
    )
    parser.add_argument("--timeout", type=int, default=45)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--workers", type=int, default=1, help="Maximum concurrent source downloads (default 1 to avoid rate limiting).")
    parser.add_argument(
        "--refresh", action="store_true",
        help="Re-download selected archives even when a valid local ZIP already exists.",
    )
    parser.add_argument(
        "--require-all",
        action="store_true",
        help="Exit with an error when any selected archive cannot be downloaded. By default, successful archives are retained and failures are listed in the manifest.",
    )
    args = parser.parse_args()
    if args.timeout <= 0 or args.retries <= 0 or args.workers <= 0:
        parser.error("--timeout, --retries and --workers must be positive")
    if args.all_hfc and args.archive:
        parser.error("use --all-hfc or --archive, not both")

    selected = list(HFC_ARCHIVES) if args.all_hfc or not args.archive else args.archive
    args.output_dir.mkdir(parents=True, exist_ok=True)
    records = []
    failures = []
    with ThreadPoolExecutor(max_workers=min(args.workers, len(selected))) as executor:
        futures = {
            executor.submit(
                download_archive,
                key,
                HFC_ARCHIVES[key],
                args.output_dir,
                args.timeout,
                args.retries,
                args.refresh,
            ): key
            for key in selected
        }
        for future in as_completed(futures):
            key = futures[future]
            try:
                record = future.result()
                records.append(record)
                print(f"Downloaded {key}: {record['bytes']:,} bytes")
            except (requests.RequestException, ValueError) as exc:
                failures.append({
                    "key": key,
                    "url": HFC_ARCHIVES[key],
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                })
                print(f"Could not download {key}: {exc}")
    order = {key: index for index, key in enumerate(selected)}
    records.sort(key=lambda row: order[row["key"]])
    failures.sort(key=lambda row: order[row["key"]])
    manifest = {
        "source_id": "human_fertility_collection",
        "retrieved_utc": datetime.now(timezone.utc).isoformat(),
        "license_policy": "Local work use with attribution; written permission required before republication",
        "public_release_allowed": False,
        "archives": records,
        "failed_archives": failures,
        "requested_archive_count": len(selected),
        "downloaded_archive_count": len(records),
    }
    manifest_path = args.output_dir / "download_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    if not records or (failures and args.require_all):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
