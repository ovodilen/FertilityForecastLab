from __future__ import annotations

import io
import zipfile

import requests

from scripts.download_fertility_sources import download_archive


class FakeResponse:
    def __init__(self, content: bytes):
        self.content = content

    def raise_for_status(self):
        return None


def make_zip_bytes(filename: str = "AUT_ASFRstand_TOT.txt") -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr(
            filename,
            "Country,Year1,Year2,Age,AgeInt,AgeDef,Vitality,ASFR\n"
            "AUT,2000,2000,25,1,ACY,Period,0.12\n",
        )
    return output.getvalue()


def test_download_archive_retries_temporary_connection_error(tmp_path, monkeypatch):
    calls = {"count": 0}
    content = make_zip_bytes()

    def fake_get(*_args, **_kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise requests.ConnectTimeout("temporary network timeout")
        return FakeResponse(content)

    monkeypatch.setattr("scripts.download_fertility_sources.requests.get", fake_get)
    monkeypatch.setattr("scripts.download_fertility_sources.time.sleep", lambda _seconds: None)

    record = download_archive(
        "asfr-standard-total",
        "https://example.test/HFC_ASFRstand_TOT.zip",
        tmp_path,
        timeout=1,
        retries=3,
    )
    assert calls["count"] == 2
    assert record["reused_cache"] is False
    assert record["sha256"]
    assert zipfile.is_zipfile(tmp_path / "HFC_ASFRstand_TOT.zip")


def test_download_archive_reuses_valid_cached_zip(tmp_path, monkeypatch):
    destination = tmp_path / "HFC_ASFRstand_TOT.zip"
    destination.write_bytes(make_zip_bytes())

    def unexpected_download(*_args, **_kwargs):
        raise AssertionError("valid cached archive should not be downloaded again")

    monkeypatch.setattr("scripts.download_fertility_sources.requests.get", unexpected_download)
    record = download_archive(
        "asfr-standard-total",
        "https://example.test/HFC_ASFRstand_TOT.zip",
        tmp_path,
        timeout=1,
        retries=1,
    )
    assert record["reused_cache"] is True


def test_download_archive_refresh_replaces_valid_cached_zip(tmp_path, monkeypatch):
    destination = tmp_path / "HFC_ASFRstand_TOT.zip"
    destination.write_bytes(make_zip_bytes("OLD_ASFRstand_TOT.txt"))
    new_content = make_zip_bytes("NEW_ASFRstand_TOT.txt")
    monkeypatch.setattr(
        "scripts.download_fertility_sources.requests.get",
        lambda *_args, **_kwargs: FakeResponse(new_content),
    )

    record = download_archive(
        "asfr-standard-total",
        "https://example.test/HFC_ASFRstand_TOT.zip",
        tmp_path,
        timeout=1,
        retries=1,
        refresh=True,
    )
    assert record["reused_cache"] is False
    with zipfile.ZipFile(destination) as archive:
        assert archive.namelist() == ["NEW_ASFRstand_TOT.txt"]
