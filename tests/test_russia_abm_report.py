import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "summarize_russia_abm_comparison.py"


def load_module():
    spec = importlib.util.spec_from_file_location("summarize_russia_abm_comparison", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_russia_report_describes_person_count_process_intervals_correctly():
    module = load_module()
    description = module.abm_semantics_description(
        "person-count", "fixed-country-origin", 32
    )

    assert "32 latent-state prototypes" in description
    assert "binomial draws over the integer number of real women" in description
    assert "sampled once for Russia at origin 2023" in description
    assert "exclude uncertainty in its composition" in description
    assert "representative weight" in description


def test_russia_report_can_describe_archived_weighted_representative_runs():
    module = load_module()
    description = module.abm_semantics_description(
        "weighted-representative", "resampled-per-replicate", 32
    )

    assert "weighted-representative level" in description
    assert "resampled within each process replicate" in description
    assert "mix event-process and initial-state sampling variation" in description


def test_russia_workflow_passes_explicit_r03_semantics():
    workflow = (ROOT / ".github" / "workflows" / "russia-abm-2036-comparison.yml").read_text(
        encoding="utf-8"
    )

    assert "--abm-event-semantics person-count" in workflow
    assert "--initial-state-policy fixed-country-origin" in workflow
    assert "--prototype-count 32" in workflow
