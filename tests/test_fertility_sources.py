from __future__ import annotations

import json
import zipfile

import duckdb
import pandas as pd

from fertility_lab.fertility_sources import (
    _hfd_filename,
    _hfc_filename,
    build_local_fertility_database,
    load_fertility_archives,
)


def test_hfd_output_names_include_all_country_archives_but_exclude_input_data():
    assert _hfd_filename("AUTasfrTRbo.txt") == ("AUT", "asfr", "TRBO")
    assert _hfd_filename("AUT_asfrTR.txt") == ("AUT", "asfr", "TR")
    assert _hfd_filename("asfrRR.txt") == ("", "asfr", "RR")
    assert _hfd_filename("AUTbirths.txt") is None
    assert _hfd_filename("AUTexpos.txt") is None


def test_hfd_output_zip_preserves_age_cohort_and_birth_order_and_ignores_input(tmp_path):
    archive_path = tmp_path / "hfd_outputs.zip"
    output = (
        "HFD constructed output file\n"
        "Downloaded from Human Fertility Database\n"
        "Country Year Age AgeInt Cohort CohInt BirthOrder OrderInt Lexis ASFR RefCode Note1\n"
        "AUT 2000 25 1 1975 1 1 1 TR 0.12000 12 0\n"
        "AUT 2001 26 1 1975 1 1 1 TR 0.13000 12 0\n"
    )
    input_data = (
        "HFD input data file\n"
        "Original source data\n"
        "Year Age Births\n"
        "2000 25 100\n"
    )
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("AUTasfrTRbo.txt", output)
        archive.writestr("AUTbirths.txt", input_data)

    observations, manifests = load_fertility_archives(
        hfd_zips=[archive_path],
        downloaded_on="2026-12-30",
    )
    assert len(observations) == 2
    assert set(observations["iso3"]) == {"AUT"}
    assert set(observations["source_id"]) == {"human_fertility_database"}
    assert set(observations["birth_order"]) == {"1"}
    assert set(observations["birth_order_scope"]) == {"by_order"}
    assert set(observations["measure_family"]) == {"asfr"}
    assert set(observations["age"]) == {"25", "26"}
    assert set(observations["year"]) == {2000, 2001}
    assert observations["public_release_allowed"].eq(False).all()
    assert manifests.iloc[0]["archive_sha256"]


def test_hfd_all_country_by_statistic_zip_uses_country_column(tmp_path):
    archive_path = tmp_path / "hfd_by_statistic.zip"
    output = (
        "HFD constructed output file\n"
        "Downloaded from Human Fertility Database\n"
        "Country Year Age AgeInt TFR\n"
        "AUT 2000 25 1 1.50\n"
        "BEL 2000 25 1 1.60\n"
    )
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("tfrTR.txt", output)

    observations, _ = load_fertility_archives(
        hfd_zips=[archive_path],
        downloaded_on="2026-12-30",
    )
    assert set(observations["iso3"]) == {"AUT", "BEL"}
    assert len(observations) == 2
    assert observations["unit"].eq("children_per_woman").all()


def test_hfc_filename_identifies_age_scale_sex_and_order():
    assert _hfc_filename("AUT_ASFRstand_BO.txt") == (
        "AUT", True, "asfrstand", "female", "standardized", "official_archive"
    )
    assert _hfc_filename("m_AUT_ASFRstand_TOT.txt") == (
        "AUT", False, "asfrstand", "male", "standardized", "official_archive"
    )
    assert _hfc_filename("AUT_TFRMAB_TOT.txt") == (
        "AUT", False, "tfrmab", "female", "not_applicable", "official_archive"
    )
    assert _hfc_filename("AUT_01_BO.txt") == (
        "AUT", True, "asfr_source_specific", "female", "original", "source_specific"
    )
    assert _hfc_filename("m_AUT_01_TOT.txt") == (
        "AUT", False, "asfr_source_specific", "male", "original", "source_specific"
    )


def test_hfc_standardized_zip_preserves_period_age_order_and_provenance(tmp_path):
    archive_path = tmp_path / "hfc_asfr_bo.zip"
    csv = (
        "Country,Region,Urban,Origin,Year1,Year2,Age,AgeInt,AgeDef,Vitality,"
        "ASFR1,ASFR2,ASFR3P,CPFR1,Collection,SourceType,RefCode,Note,Split,ExtraMethod\n"
        "AUT,All,Total,Native,2000,2000,25,1,ACY,Period,0.04,0.05,0.06,0.04,"
        "HFC,Official,17,Reviewed,0,custom\n"
        "AUT,All,Total,Native,2001,2002,26,1,ACY,Period,0.03,.,0.07,0.03,"
        "HFC,Official,17,Reviewed,1,other\n"
    )
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("AUT_ASFRstand_BO.txt", csv)

    observations, manifests = load_fertility_archives(
        hfc_zips=[archive_path],
        downloaded_on="2026-12-30",
    )
    assert len(observations) == 7
    asfr1 = observations.loc[observations["indicator_code"].eq("hfc_asfr_asfr1")]
    assert len(asfr1) == 2
    assert asfr1["birth_order"].eq("1").all()
    assert asfr1["birth_order_scope"].eq("by_order").all()
    assert asfr1["age_scale"].eq("standardized").all()
    assert asfr1["age_definition"].eq("ACY").all()
    assert asfr1["region"].eq("All").all()
    assert asfr1["urban"].eq("Total").all()
    assert asfr1["origin"].eq("Native").all()
    assert asfr1["source_type"].eq("Official").all()
    assert asfr1["split_method"].isin(["0", "1"]).all()
    assert asfr1["public_release_allowed"].eq(False).all()
    assert manifests.iloc[0]["source_id"] == "human_fertility_collection"
    # Missing values are omitted, not converted to zero.
    assert not observations["value"].eq(0).any()
    assert set(observations["dimensions_json"].map(json.loads).map(lambda row: row["ExtraMethod"])) == {"custom", "other"}


def test_hfc_male_total_and_tfr_mab_archives_preserve_native_metadata(tmp_path):
    male_zip = tmp_path / "hfc_male.zip"
    tfr_zip = tmp_path / "hfc_tfrmab.zip"
    with zipfile.ZipFile(male_zip, "w") as archive:
        archive.writestr(
            "m_AUT_ASFRstand_TOT.txt",
            "Country,Region,Urban,Origin,Year1,Year2,Age,AgeInt,AgeDef,Vitality,"
            "ASFR,Collection,SourceType,RefCode,Note,Split\n"
            "AUT,All,Total,Native,2000,2000,25,1,ACY,Period,0.10,HFC,Official,3,Note,0\n",
        )
    with zipfile.ZipFile(tfr_zip, "w") as archive:
        archive.writestr(
            "AUT_TFRMAB_TOT.txt",
            "Country,Region,Urban,Origin,Year1,Year2,Vitality,TFR,MAB,Collection,SourceType,RefCode,Note\n"
            "AUT,All,Total,Native,2000,2000,Period,1.50,28.2,HFC,Official,3,Note\n",
        )

    observations, _ = load_fertility_archives(
        hfc_zips=[male_zip, tfr_zip],
        downloaded_on="2026-12-30",
    )
    male = observations.loc[observations["measure_family"].eq("asfr")].iloc[0]
    tfr = observations.loc[observations["measure_family"].eq("tfr")].iloc[0]
    mab = observations.loc[observations["measure_family"].eq("mab")].iloc[0]
    assert male["sex"] == "male"
    assert male["birth_order_scope"] == "all_orders_combined"
    assert tfr["unit"] == "children_per_woman"
    assert mab["unit"] == "years"
    assert tfr["year"] == 2000
    assert tfr["year_start"] == 2000
    assert tfr["year_end"] == 2000


def test_local_fertility_database_is_separate_and_never_publicly_releasable(tmp_path):
    archive_path = tmp_path / "hfc.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr(
            "AUT_TFRMAB_TOT.txt",
            "Country,Region,Urban,Origin,Year1,Year2,Vitality,TFR,MAB,Collection,SourceType,RefCode,Note\n"
            "AUT,All,Total,Native,2000,2000,Period,1.50,28.2,HFC,Official,3,Note\n",
        )
    db_path = tmp_path / "local" / "fertility_sources.duckdb"
    manifest = build_local_fertility_database(
        output=db_path,
        hfc_zips=[archive_path],
        downloaded_on="2026-12-30",
    )
    assert manifest["counts"]["observations"] == 2
    assert manifest["public_release_allowed"] is False
    assert db_path.is_file()
    assert db_path.with_suffix(".manifest.json").is_file()

    connection = duckdb.connect(str(db_path), read_only=True)
    try:
        assert connection.execute(
            "SELECT COUNT(*) FROM fertility_observations"
        ).fetchone()[0] == 2
        assert connection.execute(
            "SELECT COUNT(*) FROM source_catalog WHERE public_release_allowed = FALSE"
        ).fetchone()[0] == 2
    finally:
        connection.close()



def test_multiple_hfd_output_archives_combine_without_collapsing_measures(tmp_path):
    asfr_zip = tmp_path / "hfd_asfr.zip"
    tfr_zip = tmp_path / "hfd_tfr.zip"
    with zipfile.ZipFile(asfr_zip, "w") as archive:
        archive.writestr(
            "asfrRR.txt",
            "HFD constructed output file\n"
            "Downloaded from Human Fertility Database\n"
            "Country Year Age AgeInt ASFR\n"
            "AUT 2000 25 1 0.12000\n"
            "BEL 2000 25 1 0.13000\n",
        )
    with zipfile.ZipFile(tfr_zip, "w") as archive:
        archive.writestr(
            "tfrTR.txt",
            "HFD constructed output file\n"
            "Downloaded from Human Fertility Database\n"
            "Country Year TFR\n"
            "AUT 2000 1.50\n"
            "BEL 2000 1.60\n",
        )

    observations, manifests = load_fertility_archives(
        hfd_zips=[asfr_zip, tfr_zip],
        downloaded_on="2026-12-30",
    )
    assert len(manifests) == 2
    assert len(observations) == 4
    assert set(observations["measure_family"]) == {"asfr", "tfr"}
    assert set(observations["iso3"]) == {"AUT", "BEL"}



def test_hfc_all_country_file_uses_row_iso3_not_archive_stub(tmp_path):
    archive_path = tmp_path / "hfc_all_country.zip"
    csv = (
        "Country,Year1,Year2,Age,AgeInt,AgeDef,Vitality,ASFR,Collection,SourceType,RefCode,Note,Split\n"
        "AUT,2000,2000,25,1,ACY,Period,0.12,HFC,Official,1,Note,0\n"
        "BEL,2000,2000,25,1,ACY,Period,0.13,HFC,Official,2,Note,0\n"
    )
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("HFC_ASFRstand_TOT.txt", csv)

    observations, _ = load_fertility_archives(
        hfc_zips=[archive_path],
        downloaded_on="2026-12-30",
    )
    assert set(observations["iso3"]) == {"AUT", "BEL"}
    assert set(observations["area_code"]) == {"AUT", "BEL"}
    assert observations["location_name"].isna().all()



def test_hfc_original_source_specific_archive_uses_reference_filenames(tmp_path):
    archive_path = tmp_path / "hfc_asfr_original_bo.zip"
    csv = (
        "Country,Region,Urban,Origin,Year1,Year2,Age,AgeInt,AgeDef,Vitality,"
        "ASFR1,ASFR2,Collection,SourceType,RefCode,Note,Split\n"
        "AUT,All,Total,Native,2000,2000,25,1,ACY,Period,0.04,0.05,"
        "HFC,Official,01,Note,0\n"
    )
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("AUT_01_BO.txt", csv)

    observations, _ = load_fertility_archives(
        hfc_zips=[archive_path],
        downloaded_on="2026-12-30",
    )
    assert len(observations) == 2
    assert observations["age_scale"].eq("original").all()
    assert observations["dataset_variant"].eq("source_specific").all()
    assert observations["birth_order_scope"].eq("by_order").all()
    assert observations["source_type"].eq("Official").all()
    assert observations["ref_code"].eq("01").all()



def test_hfc_official_all_country_birth_order_header_with_spaces_after_commas(tmp_path):
    archive_path = tmp_path / "hfc_asfr_bo.zip"
    txt = (
        "Country, Region, Urban, Origin, Year1, Year2, Age, AgeInt, AgeDef, Vitality, "
        "ASFR, ASFR1, ASFR2, ASFR3P, Collection, SourceType, RefCode, Note, Split\n"
        "AUT, ., Total, Native, 2000, 2000, 25, 1, ACY, Period, 0.12, 0.04, 0.05, 0.03, "
        "HFC, Official, AUT_01, Note, 0\n"
        "BEL, ., Total, Native, 2001, 2001, 26, 1, ACY, Period, 0.13, 0.05, 0.05, 0.03, "
        "HFC, Official, BEL_01, Note, 0\n"
    )
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("HFC_ASFR_BO.txt", txt)

    observations, _ = load_fertility_archives(
        hfc_zips=[archive_path],
        downloaded_on="2026-12-30",
    )
    assert set(observations["iso3"]) == {"AUT", "BEL"}
    assert set(observations["measure_family"]) == {"asfr"}
    assert set(observations["birth_order_scope"]) == {"by_order", "all_orders_combined"}
    order_rows = observations.loc[observations["birth_order"].notna()]
    total_rows = observations.loc[observations["birth_order"].isna()]
    assert set(order_rows["birth_order"]) == {"1", "2", "3P"}
    assert order_rows["birth_order_scope"].eq("by_order").all()
    assert total_rows["birth_order_scope"].eq("all_orders_combined").all()
    assert set(observations["year"]) == {2000, 2001}
    assert observations["source_type"].eq("Official").all()
