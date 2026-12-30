from __future__ import annotations

import pytest

from fertility_lab.bayestfr import chunk_iterations, load_chunk_plan


def test_bayestfr_chunk_plan_preserves_original_iteration_totals() -> None:
    plan = load_chunk_plan()
    assert sum(plan["phase2"]["chunks"]) == plan["phase2"]["total_iterations_per_chain"] == 65_000
    assert sum(plan["phase3"]["chunks"]) == plan["phase3"]["total_iterations_per_chain"] == 55_000
    assert plan["chains"] == 3


def test_bayestfr_chunks_align_with_checkpoint_buffer() -> None:
    plan = load_chunk_plan()
    buffer_size = plan["buffer_size"]
    for phase in ("phase2", "phase3"):
        assert all(value % buffer_size == 0 for value in plan[phase]["chunks"])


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
    assert chunk_iterations(phase, index) == expected


def test_chunk_iteration_lookup_rejects_out_of_range_index() -> None:
    with pytest.raises(IndexError):
        chunk_iterations("phase2", 5)
