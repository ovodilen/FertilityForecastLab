#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

from fertility_lab.wpp import download_wpp


def main():
    parser = argparse.ArgumentParser(description="Download official UN WPP2024 single-age fertility, population, exposure and mortality inputs.")
    parser.add_argument("--out", type=Path, default=Path("data/raw/wpp2024"))
    args = parser.parse_args()
    saved = download_wpp(args.out)
    for key, path in saved.items():
        print(f"{key}: {path} ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
