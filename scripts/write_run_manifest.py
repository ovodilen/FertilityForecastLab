#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy
import pandas


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def git_sha():
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", nargs="*", type=Path, default=[])
    parser.add_argument("--out", type=Path, default=Path("reports/run_manifest.json"))
    parser.add_argument(
        "--metadata-json",
        type=json.loads,
        default={},
        help="Optional JSON object describing model semantics and run configuration.",
    )
    args = parser.parse_args()
    if not isinstance(args.metadata_json, dict):
        parser.error("--metadata-json must decode to a JSON object")
    payload = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": git_sha(),
        "python": sys.version,
        "platform": platform.platform(),
        "numpy": numpy.__version__,
        "pandas": pandas.__version__,
        "input_sha256": {str(path): sha256(path) for path in args.inputs if path.is_file()},
    }
    if args.metadata_json:
        payload["model_metadata"] = args.metadata_json
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(args.out)


if __name__ == "__main__":
    main()
