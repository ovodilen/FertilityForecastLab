#!/usr/bin/env python3
"""Print a validated per-chain iteration count for one BayesTFR chunk."""
from __future__ import annotations

import argparse

BUFFER_SIZE = 100
PHASE_CHUNKS = {
    "phase2": (13_000, 13_000, 13_000, 13_000, 13_000),
    "phase3": (11_000, 11_000, 11_000, 11_000, 11_000),
}
EXPECTED_TOTALS = {"phase2": 65_000, "phase3": 55_000}


def chunk_iterations(phase: str, index: int) -> int:
    if phase not in PHASE_CHUNKS:
        raise ValueError(f"unknown BayesTFR phase: {phase}")
    chunks = PHASE_CHUNKS[phase]
    if sum(chunks) != EXPECTED_TOTALS[phase]:
        raise ValueError(f"{phase} chunks do not preserve the full MCMC iteration count")
    if any(value <= 0 or value % BUFFER_SIZE for value in chunks):
        raise ValueError(f"{phase} chunks must be positive multiples of {BUFFER_SIZE}")
    if index < 0 or index >= len(chunks):
        raise IndexError(f"{phase} chunk index {index} is out of range")
    return chunks[index]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=tuple(PHASE_CHUNKS))
    parser.add_argument("index", type=int)
    args = parser.parse_args()
    print(chunk_iterations(args.phase, args.index))


if __name__ == "__main__":
    main()
