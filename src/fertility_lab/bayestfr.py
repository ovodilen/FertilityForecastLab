"""Validation and lookup for resumable BayesTFR MCMC chunks."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PLAN_PATH = Path(__file__).resolve().parents[2] / "configs" / "bayestfr_mcmc_chunks.json"


def load_chunk_plan(path: Path = PLAN_PATH) -> dict[str, Any]:
    plan = json.loads(path.read_text(encoding="utf-8"))
    buffer_size = int(plan["buffer_size"])
    if buffer_size < 1:
        raise ValueError("buffer_size must be positive")

    for phase in ("phase2", "phase3"):
        settings = plan[phase]
        chunks = [int(value) for value in settings["chunks"]]
        total = int(settings["total_iterations_per_chain"])
        if not chunks or any(value <= 0 for value in chunks):
            raise ValueError(f"{phase} chunks must contain positive iteration counts")
        if sum(chunks) != total:
            raise ValueError(f"{phase} chunks sum to {sum(chunks)}, expected {total}")
        if any(value % buffer_size for value in chunks):
            raise ValueError(f"{phase} chunk sizes must be multiples of buffer_size")
    if int(plan["chains"]) < 1:
        raise ValueError("chains must be positive")
    return plan


def chunk_iterations(phase: str, index: int, path: Path = PLAN_PATH) -> int:
    if phase not in {"phase2", "phase3"}:
        raise ValueError(f"unknown BayesTFR phase: {phase}")
    chunks = load_chunk_plan(path)[phase]["chunks"]
    if index < 0 or index >= len(chunks):
        raise IndexError(f"{phase} chunk index {index} is out of range")
    return int(chunks[index])
