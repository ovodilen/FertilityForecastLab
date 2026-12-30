from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "global-historical-detailed-analysis.yml"


def test_detailed_analysis_runs_from_completed_global_artifact_without_retraining():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert 'workflows: ["global-historical-backtest"]' in text
    assert "types: [completed]" in text
    assert "workflow_dispatch:" in text
    assert "source_run_id:" in text
    assert "actions/download-artifact@v4" in text
    assert "inputs.source_run_id || github.event.workflow_run.id" in text
    assert "name: fertilityforecastlab-global-historical-backtest" in text
    assert "scripts/analyze_global_backtest_detail.py" in text
    assert "reports/global-backtest-detailed/**" in text
    assert "scripts/run_abm_backtest.py" not in text
    assert "cancel-in-progress" not in text


def test_detailed_analysis_workflow_only_uploads_detailed_aggregate_report_files():
    text = WORKFLOW.read_text(encoding="utf-8")
    upload = text.split("      - name: Upload detailed analysis only", 1)[1]
    assert "path: reports/global-backtest-detailed/**" in upload
    assert "input-artifact/" not in upload
    assert "forecasts/" not in upload
    assert "data/processed/" not in upload
