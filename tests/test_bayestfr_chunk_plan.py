from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bayestfr_chunk.py"
SPEC = importlib.util.spec_from_file_location("bayestfr_chunk", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
bayestfr_chunk = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bayestfr_chunk)


def test_bayestfr_chunk_plan_preserves_original_iteration_totals() -> None:
    assert sum(bayestfr_chunk.PHASE_CHUNKS["phase2"]) == bayestfr_chunk.EXPECTED_TOTALS["phase2"] == 65_000
    assert sum(bayestfr_chunk.PHASE_CHUNKS["phase3"]) == bayestfr_chunk.EXPECTED_TOTALS["phase3"] == 55_000


def test_bayestfr_chunks_align_with_checkpoint_buffer() -> None:
    for chunks in bayestfr_chunk.PHASE_CHUNKS.values():
        assert all(value % bayestfr_chunk.BUFFER_SIZE == 0 for value in chunks)


@pytest.mark.parametrize(
    ("phase", "index", "expected"),
    [
        ("phase2", 0, 13_000),
        ("phase2", 4, 13_000),
        ("phase3", 0, 11_000),
        ("phase3", 4, 11_000),
    ],
)
def test_chunk_iteration_lookup(phase: str, index: int, expected: int) -> None:
    assert bayestfr_chunk.chunk_iterations(phase, index) == expected


def test_chunk_iteration_lookup_rejects_out_of_range_index() -> None:
    with pytest.raises(IndexError):
        bayestfr_chunk.chunk_iterations("phase2", 5)
