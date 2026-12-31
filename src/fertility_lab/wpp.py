"""Download and normalize official UN WPP2024 single-age inputs.

Only the columns needed by the fertility microsimulation are read. CSV.GZ files
are processed in chunks so the full WPP catalogue does not have to fit in RAM.
"""
from __future__ import annotations

import hashlib
import json
import time
import zipfile
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import requests

MANIFEST_URL = "https://population.un.org/wpp/assets/downloads.json"
WPP_BASE = "https://population.un.org/wpp/"

WPP_FILES = {
    "fertility": "WPP2024_Fertility_by_Age1.csv.gz",
    "population_past": "WPP2024_PopulationBySingleAgeSex_Medium_1950-2023.csv.gz",
    "population_future": "WPP2024_PopulationBySingleAgeSex_Medium_2024-2100.csv.gz",
    "exposure_past": "WPP2024_PopulationExposureBySingleAgeSex_Medium_1950-2023.csv.gz",
    "exposure_future": "WPP2024_PopulationExposureBySingleAgeSex_Medium_2024-2100.csv.gz",
    "female_life_past": "WPP2024_Life_Table_Complete_Medium_Female_1950-2023.csv.gz",
    "female_life_future": "WPP2024_Life_Table_Complete_Medium_Female_2024-2100.csv.gz",
}
UPDATE_ZIP = "WPP2024_CSV_files_update.zip"
UPDATE_EXPOSURE = "WPP2024_PopulationExposureBySingleAgeSex_Medium_Update.csv"
CHUNK_ROWS = 500_000


def _walk_files(node):
    if isinstance(node, dict):
        if node.get("Path"):
            yield node
        for value in node.values():
            yield from _walk_files(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk_files(value)


def manifest_paths(manifest: dict) -> dict[str, str]:
    """Resolve required release files by exact filename in the official catalogue."""
    wanted = set(WPP_FILES.values()) | {UPDATE_ZIP}
    found = {}
    for item in _walk_files(manifest):
        name = Path(item["Path"]).name
        if name in wanted:
            found[name] = item["Path"]
    missing = wanted - found.keys()
    if missing:
        raise ValueError(f"WPP download manifest is missing expected files: {sorted(missing)}")
    return found


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _download(url: str, destination: Path, timeout: int) -> dict:
    tmp = destination.with_suffix(destination.suffix + ".part")
    with requests.get(url, stream=True, timeout=timeout) as response:
        response.raise_for_status()
        size = 0
        with tmp.open("wb") as handle:
            for block in response.iter_content(chunk_size=1024 * 1024):
                if block:
                    handle.write(block)
                    size += len(block)
        last_modified = response.headers.get("Last-Modified", "")
        stated_length = response.headers.get("Content-Length")
    if stated_length is not None and size != int(stated_length):
        tmp.unlink(missing_ok=True)
        raise IOError(f"download size mismatch for {url}: got {size}, expected {stated_length}")
    tmp.replace(destination)
    return {"bytes": size, "sha256": _sha256(destination), "last_modified": last_modified, "url": url}


def download_wpp(out_dir: Path, timeout: int = 180, include_update: bool = True) -> dict[str, Path]:
    """Download the WPP inputs and, by default, the 2026 Togo exposure update."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    response = requests.get(MANIFEST_URL, timeout=timeout)
    response.raise_for_status()
    manifest_bytes = response.content
    manifest = response.json()
    paths = manifest_paths(manifest)
    wanted = list(WPP_FILES.values()) + ([UPDATE_ZIP] if include_update else [])

    saved: dict[str, Path] = {}
    records = {}
    for index, filename in enumerate(wanted):
        if index:
            time.sleep(1.1)
        destination = out_dir / filename
        url = WPP_BASE + quote(paths[filename], safe="/()")
        if destination.exists():
            records[filename] = {"bytes": destination.stat().st_size, "sha256": _sha256(destination),
                                 "url": url, "reused": True}
        else:
            records[filename] = _download(url, destination, timeout)
        saved[filename] = destination

    if include_update:
        update_dir = out_dir / "update-2026-01-19"
        update_dir.mkdir(parents=True, exist_ok=True)
        update_csv = update_dir / UPDATE_EXPOSURE
        if not update_csv.exists():
            with zipfile.ZipFile(saved[UPDATE_ZIP]) as archive:
                matches = [name for name in archive.namelist() if Path(name).name == UPDATE_EXPOSURE]
                if len(matches) != 1:
                    raise ValueError(f"expected one {UPDATE_EXPOSURE} in {UPDATE_ZIP}; found {matches}")
                with archive.open(matches[0]) as source, update_csv.open("wb") as target:
                    while block := source.read(1024 * 1024):
                        target.write(block)
        saved["exposure_update"] = update_csv
        records[UPDATE_EXPOSURE] = {"bytes": update_csv.stat().st_size, "sha256": _sha256(update_csv),
                                    "source_archive": UPDATE_ZIP}

    (out_dir / "wpp_manifest_retrieval.json").write_text(
        json.dumps({"manifest_url": MANIFEST_URL,
                    "retrieved_utc": pd.Timestamp.now(tz="UTC").isoformat(),
                    "catalogue_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                    "files": records}, indent=2), encoding="utf-8"
    )
    return {key: (saved[name] if name in saved else saved[UPDATE_ZIP]) for key, name in WPP_FILES.items()} | (
        {"exposure_update": saved["exposure_update"]} if "exposure_update" in saved else {}
    )


def _measure_chunks(path: Path, measure: str, variant: str | None,
                    age_min: int = 0, age_max: int = 100) -> tuple[pd.DataFrame, pd.DataFrame]:
    header = pd.read_csv(path, nrows=0).columns.tolist()
    required = ["LocID", "ISO3_code", "Location", "Time", "AgeGrpStart", measure]
    missing = set(required) - set(header)
    if missing:
        raise ValueError(f"{path.name} lacks required columns {sorted(missing)}")
    usecols = required + (["Variant"] if "Variant" in header else [])
    frames, maps = [], []
    for chunk in pd.read_csv(path, usecols=usecols, chunksize=CHUNK_ROWS, low_memory=False):
        if "Variant" in chunk.columns and variant is not None:
            chunk = chunk[chunk["Variant"].astype(str) == variant]
        if chunk.empty:
            continue
        chunk["loc_id"] = pd.to_numeric(chunk["LocID"], errors="coerce")
        chunk["year"] = pd.to_numeric(chunk["Time"], errors="coerce")
        chunk["age"] = pd.to_numeric(chunk["AgeGrpStart"], errors="coerce")
        value = pd.to_numeric(chunk[measure], errors="coerce")
        keep = (chunk["loc_id"].notna() & chunk["year"].notna() & chunk["age"].between(age_min, age_max))
        if not keep.any():
            continue
        selected = chunk.loc[keep, ["loc_id", "year", "age"]].copy()
        selected[measure] = value.loc[keep].astype("float32")
        selected = selected.astype({"loc_id": "int16", "year": "int16", "age": "int8"})
        frames.append(selected)
        maps.append(chunk.loc[keep, ["loc_id", "ISO3_code", "Location"]].copy())
    if not frames:
        raise ValueError(f"no rows remained in {path.name} for {measure}")
    data = pd.concat(frames, ignore_index=True)
    mapping = pd.concat(maps, ignore_index=True).rename(columns={"ISO3_code": "iso3", "Location": "country"})
    mapping["loc_id"] = pd.to_numeric(mapping["loc_id"], errors="coerce").astype("int16")
    mapping["iso3"] = mapping["iso3"].astype("string").str.strip()
    mapping = mapping.drop_duplicates()
    conflict = mapping.groupby("loc_id")["iso3"].nunique(dropna=True)
    if (conflict > 1).any():
        raise ValueError(f"ISO3 mapping changes within {path.name}: {conflict[conflict > 1].index.tolist()}")
    mapping = mapping.drop_duplicates("loc_id").reset_index(drop=True)
    return data, mapping


def prepare_wpp_panel(raw_dir: Path, out_file: Path, variant: str = "Medium") -> pd.DataFrame:
    """Join female population stocks, exposure, qx and ASFR to one single-age panel."""
    raw_dir, out_file = Path(raw_dir), Path(out_file)
    fertility, fert_map = _measure_chunks(raw_dir / WPP_FILES["fertility"], "ASFR", variant, 15, 49)
    population_parts, population_maps = [], []
    for key in ("population_past", "population_future"):
        data, mapping = _measure_chunks(raw_dir / WPP_FILES[key], "PopFemale", variant)
        population_parts.append(data)
        population_maps.append(mapping)
    population = pd.concat(population_parts, ignore_index=True)
    population_map = pd.concat(population_maps, ignore_index=True).drop_duplicates("loc_id")

    exposure_parts, exposure_maps = [], []
    for key in ("exposure_past", "exposure_future"):
        data, mapping = _measure_chunks(raw_dir / WPP_FILES[key], "PopFemale", variant)
        exposure_parts.append(data)
        exposure_maps.append(mapping)
    exposure = pd.concat(exposure_parts, ignore_index=True)
    exposure_map = pd.concat(exposure_maps, ignore_index=True).drop_duplicates("loc_id")

    life_parts, life_maps = [], []
    for key in ("female_life_past", "female_life_future"):
        data, mapping = _measure_chunks(raw_dir / WPP_FILES[key], "qx", variant)
        life_parts.append(data)
        life_maps.append(mapping)
    life = pd.concat(life_parts, ignore_index=True)

    update_path = raw_dir / "update-2026-01-19" / UPDATE_EXPOSURE
    if not update_path.exists():
        update_path = raw_dir / UPDATE_EXPOSURE
    if update_path.exists():
        update, update_map = _measure_chunks(update_path, "PopFemale", variant)
        keys = ["loc_id", "year", "age"]
        update_index = pd.MultiIndex.from_frame(update[keys])
        exposure_index = pd.MultiIndex.from_frame(exposure[keys])
        exposure = pd.concat([exposure.loc[~exposure_index.isin(update_index)], update], ignore_index=True)
        exposure_map = pd.concat([exposure_map, update_map]).drop_duplicates("loc_id")

    population = population.rename(columns={"PopFemale": "female_population_thousands"})
    exposure = exposure.rename(columns={"PopFemale": "female_exposure_thousands"})
    keys = ["loc_id", "year", "age"]
    for name, frame in (
        ("population stock", population), ("exposure", exposure),
        ("female life table", life), ("fertility", fertility),
    ):
        if frame.duplicated(keys).any():
            duplicates = frame.loc[frame.duplicated(keys, keep=False), keys].head(5)
            raise ValueError(f"{name} contains duplicate location/year/age keys:\n{duplicates}")

    panel = population.merge(exposure, on=keys, how="left", validate="one_to_one")
    panel = panel.merge(life, on=keys, how="left", validate="one_to_one")
    panel = panel.merge(fertility, on=keys, how="left", validate="one_to_one")
    mapping = pd.concat(
        [population_map, exposure_map, *life_maps, fert_map], ignore_index=True
    ).drop_duplicates()
    conflict = mapping.groupby("loc_id")["iso3"].nunique(dropna=True)
    if (conflict > 1).any():
        raise ValueError(f"Conflicting WPP location mappings: {conflict[conflict > 1].index.tolist()}")
    mapping = mapping.drop_duplicates("loc_id")
    panel = panel.merge(mapping, on="loc_id", how="left", validate="many_to_one")
    panel["asfr_per_woman_year"] = (panel["ASFR"] / 1000.0).astype("float32")
    panel = panel.rename(columns={"qx": "female_qx"})
    panel = panel[panel["iso3"].notna() & panel["iso3"].ne("")].copy()
    panel = panel[[
        "loc_id", "iso3", "country", "year", "age",
        "female_population_thousands", "female_exposure_thousands",
        "female_qx", "asfr_per_woman_year",
    ]]
    panel = panel.sort_values(["iso3", "year", "age"]).reset_index(drop=True)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    panel.to_csv(out_file, index=False, compression="gzip" if str(out_file).endswith(".gz") else None)
    return panel
