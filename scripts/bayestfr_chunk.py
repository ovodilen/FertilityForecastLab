#!/usr/bin/env python3
"""Print a validated per-chain iteration count for one BayesTFR chunk."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fertility_lab.bayestfr import chunk_iterations  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("phase2", "phase3"))
    parser.add_argument("index", type=int)
    args = parser.parse_args()
    print(chunk_iterations(args.phase, args.index))


if __name__ == "__main__":
    main()
