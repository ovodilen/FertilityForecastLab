import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

from scripts.prepare_neuraltfr_refresh import build_refresh_panel, read_hfc_tfr_archive


def test_hfc_archive_keeps_calendar_year_tfr_only(tmp_path):
    text = """Country,Region,Urban,Origin,Year1,Year2,AgeDef,Vitality,TFR,MAB,Collection,SourceType,RefCode,Note,Split
DNK,.,.,.,2024,2024,ACY,1,1.466,31.9,HFD,vital,DNK_16,.,0
DNK,.,.,.,2025,2025,ACY,1,1.507,32.0,HFD,vital,DNK_16,.,0
DNK,.,.,.,2025,2025,ARDY,1,1.506,32.0,HFD,vital,DNK_16,.,0
DNK,.,.,.,2023,2023,ACY,1,1.497,31.7,HFD,vital,DNK_16,.,0
"""
    archive_path = tmp_path / "hfc.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("DNK_TFRMAB_TOT.txt", text)

    result = read_hfc_tfr_archive(archive_path)
    assert result[["hfc_area_code", "year", "tfr"]].values.tolist() == [
        ["DNK", 2024, 1.466],
        ["DNK", 2025, 1.507],
    ]


def test_hfc_rows_map_and_exact_duplicates_are_not_added_twice():
    base = pd.DataFrame([
        {"name": "Denmark", "id": 208, "id_reg": 150, "id_sreg": 155,
         "year": 2025, "TFR": 1.507, "source": "Existing", "dataset": "existing"},
        {"name": "Denmark", "id": 208, "id_reg": 150, "id_sreg": 155,
         "year": 2024, "TFR": 1.466, "source": "Existing", "dataset": "existing"},
    ])
    mapping = pd.DataFrame([{"loc_id": 208, "iso3": "DNK", "country": "Denmark"}])
    hfc = pd.DataFrame([
        {"hfc_area_code": "DNK", "year": 2024, "tfr": 1.466, "collection": "HFD",
         "source_type": "vital", "ref_code": "DNK_16", "note": ".", "age_def": "ACY",
         "vitality": "1", "source_file": "DNK_TFRMAB_TOT.txt"},
        {"hfc_area_code": "DNK", "year": 2025, "tfr": 1.507, "collection": "HFD",
         "source_type": "vital", "ref_code": "DNK_16", "note": ".", "age_def": "ACY",
         "vitality": "1", "source_file": "DNK_TFRMAB_TOT.txt"},
    ])

    panel, exported, audit = build_refresh_panel(base, mapping, hfc)
    assert len(panel) == 2
    assert len(exported) == 2
    assert audit["hfc_rows_mapped_to_wpp"] == 2
    assert audit["hfc_rows_added_after_exact_deduplication"] == 0


def test_hfc_note_10_is_preserved_but_not_used_for_training():
    base = pd.DataFrame([
        {"name": "Denmark", "id": 208, "id_reg": 150, "id_sreg": 155,
         "year": 2023, "TFR": 1.5, "source": "Existing", "dataset": "existing"},
    ])
    mapping = pd.DataFrame([{"loc_id": 208, "iso3": "DNK", "country": "Denmark"}])
    hfc = pd.DataFrame([
        {"hfc_area_code": "DNK", "year": 2024, "tfr": 1.4, "collection": "HFC",
         "source_type": "estimate", "ref_code": "DNK_X", "note": "10",
         "age_def": "ACY", "vitality": "", "source_file": "DNK.txt"},
    ])

    panel, exported, audit = build_refresh_panel(base, mapping, hfc)
    assert len(exported) == 1
    assert not bool(exported.iloc[0].training_included)
    assert panel.year.max() == 2023
    assert audit["hfc_rows_excluded_quality_note_10"] == 1


def test_refresh_panel_rejects_post_2025_baseline():
    base = pd.DataFrame([
        {"name": "Denmark", "id": 208, "id_reg": 150, "id_sreg": 155,
         "year": 2026, "TFR": 1.4, "source": "bad", "dataset": "bad"},
    ])
    mapping = pd.DataFrame([{"loc_id": 208, "iso3": "DNK", "country": "Denmark"}])
    hfc = pd.DataFrame(columns=[
        "hfc_area_code", "year", "tfr", "collection", "source_type",
        "ref_code", "note", "age_def", "vitality", "source_file",
    ])
    try:
        build_refresh_panel(base, mapping, hfc)
    except ValueError as exc:
        assert "after the 2025 training cutoff" in str(exc)
    else:
        raise AssertionError("Expected strict 2025 cutoff validation")



def test_national_2025_tfr_supplement_is_mapped_and_appended():
    base = pd.DataFrame([
        {"name": "Denmark", "id": 208, "id_reg": 150, "id_sreg": 155,
         "year": 2023, "TFR": 1.5, "source": "Existing", "dataset": "existing"},
    ])
    mapping = pd.DataFrame([
        {"loc_id": 392, "iso3": "JPN", "country": "Japan"},
        {"loc_id": 410, "iso3": "KOR", "country": "South Korea"},
    ])
    hfc = pd.DataFrame(columns=[
        "hfc_area_code", "year", "tfr", "collection", "source_type",
        "ref_code", "note", "age_def", "vitality", "source_file",
    ])
    national = pd.DataFrame([
        {"country": "Japan", "iso3": "JPN", "year": 2025, "tfr": 1.14,
         "source_name": "MHLW", "source_type": "official", "status": "final",
         "source_url": "https://example.test/japan", "published_on": "2026-09-30",
         "notes": "final annual TFR"},
        {"country": "South Korea", "iso3": "KOR", "year": 2025, "tfr": 0.80,
         "source_name": "MODS", "source_type": "official", "status": "final",
         "source_url": "https://example.test/korea", "published_on": "2026-08-26",
         "notes": "final annual TFR"},
    ])

    panel, exported, audit = build_refresh_panel(base, mapping, hfc, national)
    recent = panel.loc[panel.year.eq(2025)].set_index("id")

    assert recent.loc[392, "TFR"] == 1.14
    assert recent.loc[410, "TFR"] == 0.80
    assert recent.loc[392, "source"] == "NATIONAL:MHLW:final"
    assert audit["national_tfr_rows_added_after_exact_deduplication"] == 2


def test_refresh_workflow_runs_origin_2025_pooled_spline_on_refreshed_panel():
    workflow = (ROOT / ".github" / "workflows" / "neuraltfr-refresh.yml").read_text(
        encoding="utf-8"
    )
    assert "scripts/run_pooled_spline_refresh.py" in workflow
    assert "PYTHONPATH: external/NeuralTFR" in workflow
    assert "--origin 2025" in workflow
    assert "--spline-predictions external/NeuralTFR/results/baselines/spline_refresh_2025/forecast_predictions.parquet" in workflow
    assert "models/pooled-spline-2025/forecast_2025.npz" in workflow


def test_refresh_workflow_keeps_same_panel_origin_2025_and_uploads_before_push():
    workflow = (ROOT / ".github" / "workflows" / "neuraltfr-refresh.yml").read_text(
        encoding="utf-8"
    )
    panel_check = workflow.index("Verify the refreshed panel has no post-2025 observations")
    neural_fit = workflow.index("Train NeuralTFR from scratch at origin 2025")
    spline_fit = workflow.index("Train pooled spline QR at origin 2025 on the same refreshed panel")
    upload = workflow.index("Upload model outputs and aggregate source audit")
    checkpoint_push = workflow.index("Commit trained checkpoints into the project repository")

    assert panel_check < neural_fit < spline_fit < upload < checkpoint_push
    assert "--origin 2025" in workflow
    assert "--spline-predictions external/NeuralTFR/results/baselines/spline_refresh_2025/forecast_predictions.parquet" in workflow
    assert "models/pooled-spline-2025/forecast_2025.npz" in workflow
