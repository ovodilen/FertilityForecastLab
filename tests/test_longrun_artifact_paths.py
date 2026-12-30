from pathlib import Path


WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "longrun-scenario.yml"


def test_longrun_preparation_uses_repo_data_directories_before_upload() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    prepare = text.split("  prepare:", 1)[1].split("  bayestfr-phase2-1:", 1)[0]
    assert "--out data/processed/wpp2024_fertility_age.csv.gz" in prepare
    assert "--wpp data/processed/wpp2024_fertility_age.csv.gz" in prepare
    assert "--out data/processed/empirical_tfr.csv" in prepare
    assert "--panel data/processed/empirical_tfr.csv" in prepare
    assert "--out data/processed/bayestfr_empirical_2023.txt" in prepare
    assert "data/processed/**" in prepare
    assert "data/raw/wpp2024/wpp_manifest_retrieval.json" in prepare
    assert "data/raw/russia_rfd/*.xlsx" in prepare
    assert "data/raw/russia_rfd/manifest.json" in prepare


def test_longrun_jobs_use_artifact_root_paths_after_download() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    phase2 = text.split("  bayestfr-phase2-1:", 1)[1]
    assert "processed/bayestfr_empirical_2023.txt" in phase2
    assert "data/processed/bayestfr_empirical_2023.txt" not in phase2

    final_job = text.split("  project-to-2100:", 1)[1]
    assert "processed/wpp2024_fertility_age.csv.gz" in final_job
    assert "processed/empirical_tfr.csv" in final_job
    assert "processed/russia_hse_rfd_asfr.csv.xz" in final_job
    assert "results/baselines/spline/forecast_predictions.parquet" in final_job
    assert "python scripts/import_pooled_spline.py" in final_job
    assert "--out forecasts/longrun/spline_2023.csv" in final_job
    assert "--spline forecasts/longrun/spline_2023.csv" in final_job
    assert "raw/wpp2024/wpp_manifest_retrieval.json" in final_job
    assert "raw/russia_rfd/manifest.json" in final_job
    assert "data/processed/" not in final_job
    assert "data/raw/wpp2024/" not in final_job
    assert "data/raw/russia_rfd/" not in final_job


def test_longrun_final_artifact_includes_restored_inputs_and_results() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    final_artifact = text.split("      - name: Upload long-run scenario data and diagnostics", 1)[1]
    assert "processed/*.csv" in final_artifact
    assert "processed/*.csv.gz" in final_artifact
    assert "raw/wpp2024/wpp_manifest_retrieval.json" in final_artifact
    assert "raw/russia_rfd/*.xlsx" in final_artifact
    assert "forecasts/longrun/bayestfr_2023.csv" in final_artifact
    assert "forecasts/longrun/spline_2023.csv" in final_artifact


def test_longrun_workflow_replaces_previous_run_on_same_ref() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "cancel-in-progress: true" in text
