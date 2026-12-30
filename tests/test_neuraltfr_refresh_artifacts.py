from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "neuraltfr-refresh.yml"


def test_refresh_uploads_model_artifact_before_best_effort_git_push():
    text = WORKFLOW.read_text(encoding="utf-8")
    upload = text.index("name: Upload model outputs and aggregate source audit")
    commit = text.index("name: Commit trained checkpoints into the project repository")
    assert upload < commit
    assert "external/NeuralTFR/results/neuraltfr_refresh_2025/" in text
    assert "external/NeuralTFR/results/baselines/spline_refresh_2025/" in text
    assert "reports/neuraltfr-refresh/" in text


def test_refresh_checkpoint_push_rebases_and_cannot_discard_uploaded_artifact():
    text = WORKFLOW.read_text(encoding="utf-8")
    commit = text.split("name: Commit trained checkpoints into the project repository", 1)[1]
    assert "continue-on-error: true" in commit
    assert 'git fetch origin "${GITHUB_REF_NAME}"' in commit
    assert 'git rebase "origin/${GITHUB_REF_NAME}"' in commit
    assert 'git push origin "HEAD:${GITHUB_REF_NAME}"' in commit
    assert "for attempt in 1 2 3" in commit
    assert "model artifact remains available" in commit


def test_refresh_persists_both_model_checkpoints_and_provenance():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "models/neuraltfr-2025/" in text
    assert "models/pooled-spline-2025/forecast_2025.npz" in text
    assert "models/pooled-spline-2025/" in text
    assert "spline_refresh_2025/manifest.json" in text
