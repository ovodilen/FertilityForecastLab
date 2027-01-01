import importlib.util
import json
import sys
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "write_run_manifest.py"
spec = importlib.util.spec_from_file_location("write_run_manifest", SCRIPT)
manifest_writer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(manifest_writer)


def test_run_manifest_records_explicit_model_metadata(tmp_path, monkeypatch):
    input_path = tmp_path / "input.csv"
    input_path.write_text("x\n1\n", encoding="utf-8")
    output_path = tmp_path / "reports" / "run_manifest.json"
    metadata = {
        "event_semantics": "person-count",
        "initial_state_policy": "fixed-country-origin",
        "prototype_count_per_age": 32,
    }
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "write_run_manifest.py",
            "--inputs", str(input_path),
            "--out", str(output_path),
            "--metadata-json", json.dumps(metadata),
        ],
    )

    manifest_writer.main()

    result = json.loads(output_path.read_text(encoding="utf-8"))
    assert result["model_metadata"] == metadata
    assert result["input_sha256"][str(input_path)] == manifest_writer.sha256(input_path)


def test_run_manifest_rejects_non_object_metadata(tmp_path, monkeypatch):
    output_path = tmp_path / "manifest.json"
    monkeypatch.setattr(
        sys,
        "argv",
        ["write_run_manifest.py", "--out", str(output_path), "--metadata-json", "[]"],
    )

    try:
        manifest_writer.main()
    except SystemExit as error:
        assert error.code == 2
    else:
        raise AssertionError("non-object model metadata should be rejected")


def test_data_pilot_workflow_records_exact_abm_model_semantics():
    workflow = (Path(__file__).parents[1] / ".github" / "workflows" / "data-pilot.yml").read_text(
        encoding="utf-8"
    )

    assert "--metadata-json" in workflow
    assert '"event_semantics":"person-count"' in workflow
    assert '"initial_state_policy":"fixed-country-origin"' in workflow
    assert '"prototype_count_per_age":32' in workflow
    assert '"process_replicates_per_country_origin":10' in workflow
    assert '"seed":1234' in workflow
    assert '"interval_interpretation":"process-only conditional on one sampled country-origin latent population"' in workflow
