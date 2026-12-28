"""Download and normalize the official UN WPP2024 age-specific inputs."""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import requests

MANIFEST_URL = "https://population.un.org/wpp/assets/downloads.json"
WPP_BASE = "https://population.un.org/wpp/"

WPP_FILES = {
    "fertility": "WPP2024_Fertility_by_Age1.csv.gz",
    "exposure_past": "WPP2024_PopulationExposureBySingleAgeSex_Medium_1950-2023.csv.gz",
    "exposure_future": "WPP2024_PopulationExposureBySingleAgeSex_Medium_2024-2100.csv.gz",
    "female_life_past": "WPP2024_Life_Table_Complete_Medium_Female_1950-2023.csv.gz",
    "female_life_future": "WPP2024_Life_Table_Complete_Medium_Female_2024-2100.csv.gz",
}


def _walk_files(node):
    if isinstance(node, dict):
        path = node.get("Path")
        if path:
            yield node
        for value in node.values():
            yield from _walk_files(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk_files(value)


def manifest_paths(manifest: dict) -> dict[str, str]:
    found = {}
    wanted = set(WPP_FILES.values())
    for item in _walk_files(manifest):
        path = item.get("Path", "")
        name = path.rsplit("/", 1)[-1]
        if name in wanted:
            found[name] = path
    missing = wanted - found.keys()
    if missing:
        raise ValueError(f"WPP download manifest is missing expected files: {sorted(missing)}")
    return found


def download_wpp(out_dir: Path, timeout: int = 120) -> dict[str, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    response = requests.get(MANIFEST_URL, timeout=timeout)
    response.raise_for_status()
    manifest = response.json()
    paths = manifest_paths(manifest)
    saved = {}
    for key, filename in WPP_FILES.items():
        destination = out_dir / filename
        if not destination.exists():
            url = WPP_BASE + quote(paths[filename], safe="/()")
            with requests.get(url, stream=True, timeout=timeout) as data:
                data.raise_for_status()
                with destination.open("wb") as handle:
                    for chunk in data.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            handle.write(chunk)
        saved[key] = destination
    (out_dir / "wpp_manifest_retrieval.json").write_text(
        json.dumps({"manifest_url": MANIFEST_URL, "retrieved_utc": pd.Timestamp.utcnow().isoformat(),
                    "files": paths}, indent=2), encoding="utf-8"
    )
    return saved


def read_wpp_csv(path: Path) -> pd.DataFrame:
    """Read a WPP CSV or CSV.GZ without unpacking it first."""
    return pd.read_csv(path, compression="infer", low_memory=False)


def _age_column(frame: pd.DataFrame) -> pd.Series:
    if "AgeGrpStart" in frame.columns:
        return pd.to_numeric(frame["AgeGrpStart"], errors="coerce")
    if "AgeGrp" in frame.columns:
        return pd.to_numeric(frame["AgeGrp"].astype(str).str.extract(r"^(\d+)")[0], errors="coerce")
    raise ValueError("WPP file has neither AgeGrpStart nor AgeGrp")


def _common(frame: pd.DataFrame) -> pd.DataFrame:
    required = {"LocID", "Location", "Time", "ISO3_code"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"missing WPP columns: {sorted(missing)}")
    result = frame.copy()
    result["age"] = _age_column(result)
    result["year"] = pd.to_numeric(result["Time"], errors="coerce").astype("Int64")
    result["loc_id"] = pd.to_numeric(result["LocID"], errors="coerce").astype("Int64")
    result["iso3"] = result["ISO3_code"].astype("string").str.strip()
    result["country"] = result["Location"].astype("string")
    return result


def prepare_wpp_panel(raw_dir: Path, out_file: Path, variant: str = "Medium") -> pd.DataFrame:
    raw_dir, out_file = Path(raw_dir), Path(out_file)
    fertility = _common(read_wpp_csv(raw_dir / WPP_FILES["fertility"]))
    exposure_parts = [
        _common(read_wpp_csv(raw_dir / WPP_FILES["exposure_past"])),
        _common(read_wpp_csv(raw_dir / WPP_FILES["exposure_future"])),
    ]
    life_parts = [
        _common(read_wpp_csv(raw_dir / WPP_FILES["female_life_past"])),
        _common(read_wpp_csv(raw_dir / WPP_FILES["female_life_future"])),
    ]
    exposure = pd.concat(exposure_parts, ignore_index=True)
    life = pd.concat(life_parts, ignore_index=True)

    for name, frame, column in (
        ("fertility", fertility, "ASFR"),
        ("exposure", exposure, "PopFemale"),
        ("female life table", life, "qx"),
    ):
        if column not in frame.columns:
            raise ValueError(f"{name} WPP file lacks expected column {column!r}; found {list(frame.columns)}")

    for frame_name, frame in (("fertility", fertility), ("exposure", exposure), ("life", life)):
        if "Variant" in frame.columns:
            available = set(frame["Variant"].dropna().astype(str))
            if variant not in available:
                raise ValueError(f"{frame_name}: requested WPP variant {variant!r} not in {sorted(available)}")
            frame.drop(frame.index[frame["Variant"].astype(str) != variant], inplace=True)

    keys = ["loc_id", "iso3", "country", "year", "age"]
    fert = fertility[keys + ["ASFR"]].rename(columns={"ASFR": "asfr_per_1000"})
    exp = exposure[keys + ["PopFemale"]].rename(columns={"PopFemale": "female_exposure_thousands"})
    qx = life[keys + ["qx"]].rename(columns={"qx": "female_qx"})
    for name, frame in (("fertility", fert), ("exposure", exp), ("life", qx)):
        if frame.duplicated(["loc_id", "year", "age"]).any():
            raise ValueError(f"{name} input is not unique by country/year/age after variant filtering")

    # Start from the full female exposure table so ages outside the reproductive
    # schedule (children and older women) remain available for the agent cohorts.
    panel = exp.merge(qx, on=keys, how="left", validate="one_to_one")
    panel = panel.merge(fert, on=keys, how="left", validate="one_to_one")
    panel["asfr_per_woman_year"] = pd.to_numeric(panel["asfr_per_1000"], errors="coerce") / 1000.0
    panel["female_exposure_thousands"] = pd.to_numeric(panel["female_exposure_thousands"], errors="coerce")
    panel["female_qx"] = pd.to_numeric(panel["female_qx"], errors="coerce")
    panel = panel[panel["age"].between(0, 100) & panel["iso3"].notna()].copy()
    panel["age"] = panel["age"].astype(int)
    panel["year"] = panel["year"].astype(int)
    panel = panel.sort_values(["iso3", "year", "age"]).reset_index(drop=True)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    panel.to_csv(out_file, index=False, compression="gzip" if str(out_file).endswith(".gz") else None)
    return panel
