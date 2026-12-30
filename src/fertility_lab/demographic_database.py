"""Reproducible, source-aware demographic feature database for FertilityFusionNet."""
from __future__ import annotations

import hashlib
import json
import re
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote

import numpy as np
import pandas as pd
import requests

WPP_MANIFEST_URL = "https://population.un.org/wpp/assets/downloads.json"
WPP_BASE_URL = "https://population.un.org/wpp/"
WPP_FILES = {
    "indicators": "WPP2024_Demographic_Indicators_Medium.csv.gz",
    "indicator_notes": "WPP2024_Demographic_Indicators_notes.csv",
    "population_past": "WPP2024_PopulationBySingleAgeSex_Medium_1950-2023.csv.gz",
    "population_future": "WPP2024_PopulationBySingleAgeSex_Medium_2024-2100.csv.gz",
    "deaths_past": "WPP2024_DeathsBySingleAgeSex_Medium_1950-2023.csv.gz",
    "deaths_future": "WPP2024_DeathsBySingleAgeSex_Medium_2024-2100.csv.gz",
    "exposure_past": "WPP2024_PopulationExposureBySingleAgeSex_Medium_1950-2023.csv.gz",
    "exposure_future": "WPP2024_PopulationExposureBySingleAgeSex_Medium_2024-2100.csv.gz",
    "update": "WPP2024_CSV_files_update.zip",
}

# The WDI target/proxy series are kept in the database, but may not be used as
# contemporaneous predictors. The training builder must apply temporal lags.
WDI_INDICATORS = {
    "SP.POP.TOTL": ("Total population", "persons", "population", "predictor"),
    "SP.POP.GROW": ("Population growth (annual %)", "percent", "population", "predictor"),
    "SP.URB.TOTL.IN.ZS": ("Urban population (% of total)", "percent", "urbanization", "predictor"),
    "SP.RUR.TOTL.ZS": ("Rural population (% of total)", "percent", "urbanization", "predictor"),
    "SP.DYN.CBRT.IN": ("Birth rate, crude (per 1,000 people)", "per_1000_persons", "fertility", "target_proxy"),
    "SP.DYN.CDRT.IN": ("Death rate, crude (per 1,000 people)", "per_1000_persons", "mortality", "predictor"),
    "SP.DYN.LE00.IN": ("Life expectancy at birth, total", "years", "mortality", "predictor"),
    "SP.DYN.TFRT.IN": ("Fertility rate, total", "children_per_woman", "fertility", "target_proxy"),
    "SP.ADO.TFRT": ("Adolescent fertility rate", "births_per_1000_women_15_19", "fertility", "target_proxy"),
    "SP.DYN.IMRT.IN": ("Infant mortality rate", "per_1000_live_births", "mortality", "predictor"),
    "SH.DYN.MORT": ("Under-five mortality rate", "per_1000_live_births", "mortality", "predictor"),
    "SH.STA.MMRT": ("Maternal mortality ratio", "per_100000_live_births", "mortality", "predictor"),
    "SP.POP.0014.TO.ZS": ("Population ages 0-14 (% of total)", "percent", "age_structure", "predictor"),
    "SP.POP.1564.TO.ZS": ("Population ages 15-64 (% of total)", "percent", "age_structure", "predictor"),
    "SP.POP.65UP.TO.ZS": ("Population ages 65 and above (% of total)", "percent", "age_structure", "predictor"),
    "SL.TLF.CACT.FE.ZS": ("Female labour force participation rate", "percent", "labour", "predictor"),
    "SL.UEM.TOTL.FE.ZS": ("Female unemployment rate", "percent", "labour", "predictor"),
    "SE.SEC.ENRR.FE": ("School enrollment, secondary, female", "percent", "education", "predictor"),
    "SE.TER.ENRR.FE": ("School enrollment, tertiary, female", "percent", "education", "predictor"),
    "SE.ADT.LITR.FE.ZS": ("Literacy rate, adult female", "percent", "education", "predictor"),
    "SH.FPL.SATM.ZS": ("Demand for family planning satisfied by modern methods", "percent", "reproductive_health", "predictor"),
    "NY.GDP.PCAP.PP.KD": ("GDP per capita, PPP (constant international $)", "international_dollars", "economy", "predictor"),
    "NY.GDP.PCAP.KD": ("GDP per capita (constant US$)", "US_dollars", "economy", "predictor"),
    "NY.GDP.MKTP.KD.ZG": ("GDP growth (annual %)", "percent", "economy", "predictor"),
    "FP.CPI.TOTL.ZG": ("Inflation, consumer prices (annual %)", "percent", "economy", "predictor"),
    "SI.POV.GINI": ("Gini index", "index", "inequality", "predictor"),
    "SI.POV.NAHC": ("Poverty headcount ratio at national poverty lines", "percent", "inequality", "predictor"),
    "SH.XPD.CHEX.PC.CD": ("Current health expenditure per capita", "US_dollars", "health_system", "predictor"),
    "SH.XPD.CHEX.GD.ZS": ("Current health expenditure (% of GDP)", "percent", "health_system", "predictor"),
    "SH.MED.PHYS.ZS": ("Physicians (per 1,000 people)", "per_1000_persons", "health_system", "predictor"),
    "SH.STA.BRTC.ZS": ("Births attended by skilled health staff", "percent", "reproductive_health", "predictor"),
}

BASE_OBSERVATION_COLUMNS = [
    "iso3", "geo_name", "year", "age", "sex", "birth_cohort",
    "age_group", "indicator_code", "value", "unit", "category",
    "source_id", "source_release", "observation_status", "is_projection",
    "feature_role", "source_note",
]
WPP_ID_COLUMNS = {
    "SortOrder", "LocID", "ISO3_code", "ISO2_code", "SDMX_code",
    "LocTypeID", "LocTypeName", "ParentID", "Location", "VarID",
    "Variant", "Time", "MidPeriod", "AgeGrp", "AgeGrpStart",
    "AgeGrpSpan", "AgeGrpLabel",
}
SEX_LABELS = {
    "male": "male", "female": "female", "total": "both",
    "both": "both", "m": "male", "f": "female", "b": "both",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _walk_manifest(node):
    if isinstance(node, dict):
        if node.get("Path"):
            yield str(node["Path"])
        for value in node.values():
            yield from _walk_manifest(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk_manifest(value)


def download_wpp_files(raw_dir: Path, timeout: int = 180) -> tuple[dict[str, Path], list[dict]]:
    """Download only the WPP files needed by the first database build."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    response = requests.get(WPP_MANIFEST_URL, timeout=timeout)
    response.raise_for_status()
    manifest_bytes = response.content
    manifest = response.json()
    available = {}
    for value in _walk_manifest(manifest):
        available[Path(value).name] = value

    missing = set(WPP_FILES.values()) - available.keys()
    if missing:
        raise ValueError(f"WPP catalogue lacks required files: {sorted(missing)}")

    paths: dict[str, Path] = {}
    records = []
    for key, filename in WPP_FILES.items():
        destination = raw_dir / filename
        source_url = WPP_BASE_URL + quote(available[filename], safe="/()")
        reused_cache = destination.exists()
        if not reused_cache:
            temporary = destination.with_suffix(destination.suffix + ".part")
            with requests.get(source_url, stream=True, timeout=timeout) as download:
                download.raise_for_status()
                with temporary.open("wb") as stream:
                    for block in download.iter_content(chunk_size=1024 * 1024):
                        if block:
                            stream.write(block)
            temporary.replace(destination)
        paths[key] = destination
        records.append({
            "source_id": "un_wpp2024",
            "asset": filename,
            "url": source_url,
            "bytes": destination.stat().st_size,
            "sha256": sha256_file(destination),
            "reused_cache": reused_cache,
        })

    (raw_dir / "wpp_download_manifest.json").write_text(
        json.dumps({
            "catalogue_url": WPP_MANIFEST_URL,
            "catalogue_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
            "assets": records,
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _extract_togo_updates(paths["update"], raw_dir)
    return paths, records


def _extract_togo_updates(archive_path: Path, raw_dir: Path) -> dict[str, Path]:
    update_dir = raw_dir / "update_2026_01_19"
    update_dir.mkdir(parents=True, exist_ok=True)
    extracted = {}
    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.namelist():
            if member.lower().endswith(".csv"):
                name = Path(member).name
                target = update_dir / name
                if not target.exists():
                    with archive.open(member) as source, target.open("wb") as output:
                        while block := source.read(1024 * 1024):
                            output.write(block)
                extracted[name] = target
    return extracted


def _apply_update(base: pd.DataFrame, update: pd.DataFrame | None, keys: list[str]) -> pd.DataFrame:
    if update is None or update.empty:
        return base
    if not set(keys).issubset(base.columns) or not set(keys).issubset(update.columns):
        return base
    update = update.copy()
    for column in base.columns:
        if column not in update.columns:
            update[column] = np.nan
    update = update[base.columns]
    update_keys = pd.MultiIndex.from_frame(update[keys])
    base_keys = pd.MultiIndex.from_frame(base[keys])
    return pd.concat([base.loc[~base_keys.isin(update_keys)], update], ignore_index=True)


def _country_rows(frame: pd.DataFrame) -> pd.DataFrame:
    if "ISO3_code" not in frame.columns or "Time" not in frame.columns:
        raise ValueError("WPP file must contain ISO3_code and Time")
    data = frame.copy()
    data["iso3"] = data["ISO3_code"].astype("string").str.strip().str.upper()
    data["geo_name"] = data.get("Location", "").astype("string").str.strip()
    data["year"] = pd.to_numeric(data["Time"], errors="coerce")
    valid = data["iso3"].str.fullmatch(r"[A-Z]{3}", na=False) & data["year"].notna()
    if "LocTypeName" in data.columns:
        country_area = data["LocTypeName"].astype("string").str.casefold().isin(
            {"country/area", "country or area", "country"}
        )
        if country_area.any():
            valid &= country_area
    return data.loc[valid].copy()


def _find_age_column(frame: pd.DataFrame) -> str:
    for candidate in ("AgeGrpStart", "AgeGrp", "Age"):
        if candidate in frame.columns:
            return candidate
    raise ValueError("WPP age-disaggregated file has no recognized age column")


def _sex_value_columns(frame: pd.DataFrame, prefix: str) -> dict[str, str]:
    result = {}
    pattern = re.compile(rf"^{re.escape(prefix)}(Male|Female|Total|Both)$", re.IGNORECASE)
    for column in frame.columns:
        match = pattern.match(str(column))
        if match:
            result[SEX_LABELS[match.group(1).lower()]] = column
    if not result:
        raise ValueError(
            f"No {prefix}Male/{prefix}Female columns found; found {list(frame.columns)}"
        )
    return result


def _age_sex_observations(
    frame: pd.DataFrame,
    *,
    prefix: str,
    indicator_prefix: str,
    source_id: str,
    source_release: str,
    unit: str,
    scale: float,
    feature_role: str,
) -> pd.DataFrame:
    data = _country_rows(frame)
    age_column = _find_age_column(data)
    data["age"] = pd.to_numeric(data[age_column], errors="coerce")
    data = data.loc[data["age"].notna() & data["age"].between(0, 100)].copy()
    sex_columns = _sex_value_columns(data, prefix)
    id_vars = ["iso3", "geo_name", "year", "age"]
    parts = []
    for sex, column in sex_columns.items():
        part = data[id_vars + [column]].rename(columns={column: "value"})
        part["value"] = pd.to_numeric(part["value"], errors="coerce") * scale
        part = part.dropna(subset=["value"])
        part["sex"] = sex
        part["birth_cohort"] = part["year"].astype(int) - part["age"].astype(int)
        part["indicator_code"] = f"{indicator_prefix}_{sex}"
        part["unit"] = unit
        part["category"] = "population" if prefix == "Pop" else "mortality"
        part["source_id"] = source_id
        part["source_release"] = source_release
        part["observation_status"] = np.where(part["year"] <= 2023, "model_estimate", "projection")
        part["is_projection"] = part["year"] > 2023
        part["feature_role"] = "scenario_only" if part["is_projection"].any() else feature_role
        part["source_note"] = (
            "UN WPP2024; single-year age; population in persons after unit conversion; "
            "birth cohort approximated as calendar year minus age."
            if prefix == "Pop" else
            "UN WPP2024; deaths by single age and sex; counts in persons after unit conversion."
        )
        part["age_group"] = pd.NA
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


def _read_wpp_notes(path: Path) -> dict[str, dict[str, str]]:
    notes = pd.read_csv(path, dtype=str).fillna("")
    if notes.empty:
        return {}
    normalized = {str(column).casefold().replace("_", "").replace(" ", ""): column
                  for column in notes.columns}
    code_col = next((normalized[k] for k in ("indicatorcode", "indicator", "code", "variable")
                     if k in normalized), notes.columns[0])
    name_col = next((normalized[k] for k in ("indicatorname", "name", "description", "indicator")
                     if k in normalized and normalized[k] != code_col), None)
    unit_col = next((normalized[k] for k in ("unit", "units", "measurementunit")
                     if k in normalized), None)
    result = {}
    for _, row in notes.iterrows():
        code = str(row[code_col]).strip()
        if code:
            result[code] = {
                "name": str(row[name_col]).strip() if name_col else code,
                "unit": str(row[unit_col]).strip() if unit_col else "as_published",
            }
    return result


def wpp_indicator_observations(path: Path, notes_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    frame = pd.read_csv(path, low_memory=False)
    frame = _country_rows(frame)
    notes = _read_wpp_notes(notes_path)
    id_columns = set(WPP_ID_COLUMNS) | {"iso3", "geo_name", "year"}
    value_columns = []
    for column in frame.columns:
        if column in id_columns:
            continue
        numeric = pd.to_numeric(frame[column], errors="coerce")
        if numeric.notna().any():
            value_columns.append(column)
    if not value_columns:
        raise ValueError("No numeric WPP demographic indicators were found")
    long = frame[["iso3", "geo_name", "year", *value_columns]].melt(
        id_vars=["iso3", "geo_name", "year"],
        var_name="indicator_code",
        value_name="value",
    )
    long["value"] = pd.to_numeric(long["value"], errors="coerce")
    long = long.dropna(subset=["value"])
    long["year"] = long["year"].astype(int)
    long["age"] = pd.NA
    long["sex"] = pd.NA
    long["birth_cohort"] = pd.NA
    long["age_group"] = pd.NA
    long["unit"] = long["indicator_code"].map(
        lambda code: notes.get(code, {}).get("unit", "as_published")
    )
    long["category"] = long["indicator_code"].map(_wpp_category)
    long["source_id"] = "un_wpp2024"
    long["source_release"] = "WPP2024 Medium; 2026-01-19 Togo update applied where supplied"
    long["observation_status"] = np.where(long["year"] <= 2023, "model_estimate", "projection")
    long["is_projection"] = long["year"] > 2023
    long["feature_role"] = long["indicator_code"].map(_wpp_feature_role)
    long.loc[long["is_projection"], "feature_role"] = "scenario_only"
    long["source_note"] = long["indicator_code"].map(
        lambda code: notes.get(code, {}).get("name", code)
    )
    catalog = pd.DataFrame([
        {
            "indicator_code": code,
            "indicator_name": notes.get(code, {}).get("name", code),
            "unit": notes.get(code, {}).get("unit", "as_published"),
            "category": _wpp_category(code),
            "source_id": "un_wpp2024",
            "default_feature_role": _wpp_feature_role(code),
        }
        for code in value_columns
    ])
    return long[BASE_OBSERVATION_COLUMNS], catalog


def _wpp_category(code: str) -> str:
    token = code.casefold()
    if "tfr" in token or "asfr" in token or "birth" in token or token == "cbr":
        return "fertility"
    if "death" in token or "mort" in token or "life" in token or token.startswith("lex"):
        return "mortality"
    if "migration" in token or "migr" in token or "cnmr" in token:
        return "migration"
    if "population" in token or "pop" in token or "medianage" in token or "density" in token:
        return "population"
    if "growth" in token or "change" in token:
        return "population_dynamics"
    return "demography"


def _wpp_feature_role(code: str) -> str:
    token = code.casefold()
    if any(part in token for part in ("tfr", "asfr", "birth", "cbr")):
        return "target_proxy"
    return "predictor"


def wpp_age_observations(paths: dict[str, Path]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    frames = []
    for key, indicator, prefix, unit, role in (
        ("population_past", "population_single_age", "Pop", "persons", "predictor"),
        ("population_future", "population_single_age", "Pop", "persons", "scenario_only"),
        ("deaths_past", "deaths_single_age", "Deaths", "persons", "predictor"),
        ("deaths_future", "deaths_single_age", "Deaths", "persons", "scenario_only"),
        ("exposure_past", "population_exposure_single_age", "Pop", "person_years", "predictor"),
        ("exposure_future", "population_exposure_single_age", "Pop", "person_years", "scenario_only"),
    ):
        source_file = paths[key]
        frame = pd.read_csv(source_file, low_memory=False)
        if key == "exposure_future":
            update_path = (
                paths["update"].parent / "update_2026_01_19"
                / "WPP2024_PopulationExposureBySingleAgeSex_Medium_Update.csv"
            )
            if update_path.is_file():
                update = pd.read_csv(update_path, low_memory=False)
                frame = _apply_update(frame, update, ["LocID", "Time", "AgeGrpStart"])
        frame = _country_rows(frame)
        age_obs = _age_sex_observations(
            frame,
            prefix=prefix,
            indicator_prefix=indicator,
            source_id="un_wpp2024",
            source_release="WPP2024 Medium",
            unit=unit,
            scale=1000.0,
            feature_role=role,
        )
        if key.startswith("population_"):
            age_obs["category"] = "population"
        elif key.startswith("deaths_"):
            age_obs["category"] = "mortality"
        else:
            age_obs["category"] = "population_exposure"
        frames.append(age_obs)

    observations = pd.concat(frames, ignore_index=True)
    population = observations.loc[observations["indicator_code"].str.startswith(
        "population_single_age_"
    )].copy()
    deaths = observations.loc[observations["indicator_code"].str.startswith(
        "deaths_single_age_"
    )].copy()
    exposure = observations.loc[observations["indicator_code"].str.startswith(
        "population_exposure_single_age_"
    )].copy()
    death_rate = _derive_age_specific_death_rates(deaths, exposure)
    return pd.concat([observations, death_rate], ignore_index=True), population, deaths


def _derive_age_specific_death_rates(deaths: pd.DataFrame, exposure: pd.DataFrame) -> pd.DataFrame:
    keys = ["iso3", "year", "age", "sex"]
    d = deaths[keys + ["value", "is_projection", "observation_status"]].rename(
        columns={"value": "deaths"}
    )
    e = exposure[keys + ["value"]].rename(columns={"value": "exposure"})
    joined = d.merge(e, on=keys, how="inner", validate="one_to_one")
    joined = joined.loc[joined["exposure"] > 0].copy()
    joined["value"] = 1000.0 * joined["deaths"] / joined["exposure"]
    joined["indicator_code"] = "age_specific_death_rate_per_1000_person_years_" + joined["sex"]
    joined["geo_name"] = ""
    joined["birth_cohort"] = joined["year"].astype(int) - joined["age"].astype(int)
    joined["age_group"] = pd.NA
    joined["unit"] = "deaths_per_1000_person_years"
    joined["category"] = "mortality"
    joined["source_id"] = "un_wpp2024"
    joined["source_release"] = "WPP2024 Medium; deaths divided by population exposure"
    joined["feature_role"] = np.where(joined["is_projection"], "scenario_only", "predictor")
    joined["source_note"] = "Derived from WPP2024 age/sex deaths and matching population exposure."
    return joined[BASE_OBSERVATION_COLUMNS]


def empirical_tfr_observations(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    required = {"iso3", "year", "tfr"}
    if required - set(frame.columns):
        raise ValueError(f"Empirical TFR panel lacks {sorted(required - set(frame.columns))}")
    if "is_observed" in frame.columns:
        frame = frame.loc[frame["is_observed"].fillna(False).astype(bool)].copy()
    result = pd.DataFrame({
        "iso3": frame["iso3"].astype(str).str.upper(),
        "geo_name": frame.get("country", "").astype(str),
        "year": pd.to_numeric(frame["year"], errors="raise").astype(int),
        "age": pd.NA, "sex": pd.NA, "birth_cohort": pd.NA, "age_group": pd.NA,
        "indicator_code": "tfr_empirical_annual_median",
        "value": pd.to_numeric(frame["tfr"], errors="raise"),
        "unit": "children_per_woman",
        "category": "fertility",
        "source_id": "fertility_lab_empirical_panel",
        "source_release": "Existing project empirical TFR panel; annual median convention",
        "observation_status": "observed_compilation",
        "is_projection": False,
        "feature_role": "target",
        "source_note": frame.get("sources", "").astype(str),
    })
    return result[BASE_OBSERVATION_COLUMNS]


def _fetch_wdi_indicator(code: str, start_year: int, end_year: int, timeout: int):
    url = f"https://api.worldbank.org/v2/country/all/indicator/{code}"
    records = []
    page = 1
    total_pages = 1
    while page <= total_pages:
        response = requests.get(
            url,
            params={
                "format": "json",
                "per_page": 20000,
                "page": page,
                "date": f"{start_year}:{end_year}",
                "source": 2,
            },
            headers={"User-Agent": "FertilityForecastLab/1.0"},
            timeout=timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, list) or not payload:
            raise ValueError(f"Unexpected World Bank response for {code}")
        metadata = payload[0]
        if "message" in metadata:
            raise ValueError(f"World Bank rejected indicator {code}: {metadata['message']}")
        total_pages = int(metadata.get("pages", 1))
        rows = payload[1] if len(payload) > 1 and payload[1] else []
        for row in rows:
            value = row.get("value")
            country = row.get("country") or {}
            iso3 = str(row.get("countryiso3code") or "").upper()
            year = pd.to_numeric(row.get("date"), errors="coerce")
            if value is None or not re.fullmatch(r"[A-Z]{3}", iso3) or pd.isna(year):
                continue
            if (country.get("region") or {}).get("id") == "NA":
                continue
            spec = WDI_INDICATORS[code]
            records.append({
                "iso3": iso3,
                "geo_name": country.get("value", ""),
                "year": int(year),
                "age": None,
                "sex": None,
                "birth_cohort": None,
                "age_group": None,
                "indicator_code": code,
                "value": float(value),
                "unit": spec[1],
                "category": spec[2],
                "source_id": "world_bank_wdi",
                "source_release": "World Development Indicators API; source=2",
                "observation_status": "wdi_published",
                "is_projection": False,
                "feature_role": spec[3],
                "source_note": spec[0] + (f"; source note: {row.get('obs_status')}" if row.get("obs_status") else ""),
            })
        page += 1
    return records


def world_bank_observations(start_year: int = 1960, end_year: int = 2026,
                            timeout: int = 90, workers: int = 5) -> tuple[pd.DataFrame, list[dict]]:
    """Download selected WDI series, preserving sparse values and indicator roles."""
    all_records = []
    manifest = []
    errors = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(_fetch_wdi_indicator, code, start_year, end_year, timeout): code
            for code in WDI_INDICATORS
        }
        for future in as_completed(futures):
            code = futures[future]
            try:
                rows = future.result()
                all_records.extend(rows)
                manifest.append({
                    "source_id": "world_bank_wdi",
                    "asset": code,
                    "url": f"https://api.worldbank.org/v2/country/all/indicator/{code}",
                    "rows": len(rows),
                    "status": "downloaded" if rows else "no_observations_in_period",
                })
            except requests.HTTPError as exc:
                if exc.response is not None and exc.response.status_code == 404:
                    manifest.append({
                        "source_id": "world_bank_wdi",
                        "asset": code,
                        "url": f"https://api.worldbank.org/v2/country/all/indicator/{code}",
                        "rows": 0,
                        "status": "indicator_not_found",
                    })
                else:
                    errors.append(f"{code}: {exc}")
            except Exception as exc:
                errors.append(f"{code}: {exc}")
    if errors:
        raise RuntimeError("World Bank indicator intake failed:\n" + "\n".join(sorted(errors)))
    frame = pd.DataFrame(all_records, columns=BASE_OBSERVATION_COLUMNS)
    catalog = [
        {
            "indicator_code": code,
            "indicator_name": spec[0],
            "unit": spec[1],
            "category": spec[2],
            "source_id": "world_bank_wdi",
            "default_feature_role": spec[3],
        }
        for code, spec in WDI_INDICATORS.items()
    ]
    return frame, manifest


def population_age_tables(population: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    if population.empty:
        return pd.DataFrame(), pd.DataFrame()
    pop = population.copy()
    pop["age"] = pd.to_numeric(pop["age"], errors="coerce").astype("Int64")
    pop["year"] = pd.to_numeric(pop["year"], errors="raise").astype(int)
    pop["birth_cohort"] = pop["year"] - pop["age"]
    pop["age_group_start"] = (pop["age"] // 5) * 5
    pop.loc[pop["age"] >= 100, "age_group_start"] = 100
    pop["age_group"] = pop["age_group_start"].map(
        lambda x: "100+" if x == 100 else f"{int(x):02d}-{int(x)+4:02d}"
    )
    cohort = (
        pop.groupby(["iso3", "geo_name", "year", "birth_cohort", "sex"], as_index=False,
                    dropna=False)["value"].sum()
        .rename(columns={"value": "population"})
    )
    grouped = (
        pop.groupby(["iso3", "geo_name", "year", "age_group_start", "age_group", "sex"],
                    as_index=False, dropna=False)["value"].sum()
        .rename(columns={"value": "population"})
    )
    totals = grouped.groupby(["iso3", "year", "sex"], as_index=False)["population"].sum()
    totals = totals.rename(columns={"population": "sex_total"})
    grouped = grouped.merge(totals, on=["iso3", "year", "sex"], how="left", validate="many_to_one")
    grouped["share_of_sex_population"] = np.divide(
        grouped["population"], grouped["sex_total"],
        out=np.full(len(grouped), np.nan), where=grouped["sex_total"].to_numpy() > 0
    )
    grouped = grouped.drop(columns=["sex_total"])
    return grouped, cohort


def _source_catalog() -> pd.DataFrame:
    rows = [
        ("un_wpp2024", "UN World Population Prospects 2024", "CC BY 3.0 IGO",
         "https://population.un.org/wpp/", "Downloaded in this build; historical estimates and future projections are tagged separately."),
        ("world_bank_wdi", "World Development Indicators", "CC BY 4.0",
         "https://data.worldbank.org/products/wdi", "Selected annual social, economic, education, labour and health indicators."),
        ("fertility_lab_empirical_panel", "FertilityForecastLab empirical TFR panel", "See upstream source terms",
         "https://github.com/FaMori/NeuralTFR", "Existing project panel; source provenance retained in source_note."),
        ("who_gho", "WHO Global Health Observatory", "Check indicator-specific terms",
         "https://www.who.int/data/gho", "Catalogued for later intake; OData API."),
        ("unesco_uis", "UNESCO Institute for Statistics", "Check dataset terms",
         "https://databrowser.uis.unesco.org/resources/bulk", "Catalogued for later intake; official bulk CSV."),
        ("ilostat", "ILOSTAT", "Check dataset terms",
         "https://ilostat.ilo.org/data/bulk/", "Catalogued for later intake; bulk CSV/SDMX."),
        ("unicef", "UNICEF Data Warehouse", "Check dataset terms",
         "https://data.unicef.org/", "Catalogued for later intake; SDMX API."),
        ("un_family_planning", "UN World Contraceptive Use / Family Planning", "Check dataset terms",
         "https://www.un.org/development/desa/pd/data/family-planning-data", "Catalogued for later intake; survey observations and modelled projections remain distinct."),
        ("undp_hdr", "UNDP Human Development Reports", "Check dataset terms",
         "https://hdr.undp.org/data-center/documentation-and-downloads", "Catalogued for later intake; HDI, gender and inequality time series."),
        ("oecd_family", "OECD Family Database", "Check dataset terms",
         "https://www.oecd.org/en/data/datasets/oecd-family-database.html", "Catalogued for later intake; family policy and outcomes."),
        ("wiid", "World Income Inequality Database", "Check dataset terms",
         "https://www.wider.unu.edu/database/world-income-inequality-database-wiid", "Catalogued for later intake; country-year inequality observations."),
        ("ipums", "IPUMS International", "Registration and extract-specific terms",
         "https://international.ipums.org/international/", "Census microdata; no unattended bulk download; harmonized extract workflow required."),
    ]
    return pd.DataFrame(rows, columns=[
        "source_id", "source_name", "license_or_access", "source_url", "intake_status"
    ])


def build_database(raw_dir: Path, db_path: Path, empirical_tfr_path: Path,
                   wpp_panel_path: Path, start_year: int = 1960, end_year: int = 2026,
                   timeout: int = 90) -> dict:
    """Download, harmonize and write the first DuckDB demographic feature store."""
    raw_dir, db_path = Path(raw_dir), Path(db_path)
    raw_dir.mkdir(parents=True, exist_ok=True)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    paths, wpp_manifest = download_wpp_files(raw_dir, timeout=timeout)

    # Apply the official January 2026 Togo update where matching tables exist.
    update_files = _extract_togo_updates(paths["update"], raw_dir)
    demo_update = next((p for name, p in update_files.items()
                        if name == "WPP2024_Demographic_Indicators_Medium_Update.csv"), None)
    demo = pd.read_csv(paths["indicators"], low_memory=False)
    if demo_update is not None:
        demo = _apply_update(demo, pd.read_csv(demo_update, low_memory=False), ["LocID", "Time"])
    demo_path = raw_dir / "demographic_indicators_effective.csv"
    demo.to_csv(demo_path, index=False)
    wpp_long, wpp_catalog = wpp_indicator_observations(
        demo_path, paths["indicator_notes"]
    )

    age_observations, population, _ = wpp_age_observations(paths)
    tfr = empirical_tfr_observations(empirical_tfr_path)
    if Path(wpp_panel_path).is_file():
        asfr = pd.read_csv(wpp_panel_path, usecols=[
            "iso3", "year", "age", "asfr_per_woman_year"
        ])
        asfr = asfr.dropna(subset=["asfr_per_woman_year"]).copy()
        asfr_obs = pd.DataFrame({
            "iso3": asfr["iso3"].astype(str).str.upper(),
            "geo_name": "",
            "year": asfr["year"].astype(int),
            "age": asfr["age"].astype(int),
            "sex": "female",
            "birth_cohort": asfr["year"].astype(int) - asfr["age"].astype(int),
            "age_group": pd.NA,
            "indicator_code": "asfr_wpp2024_per_woman_year",
            "value": asfr["asfr_per_woman_year"].astype(float),
            "unit": "births_per_woman_year",
            "category": "fertility",
            "source_id": "un_wpp2024",
            "source_release": "WPP2024 age-specific fertility; existing normalized project panel",
            "observation_status": np.where(asfr["year"] <= 2023, "model_estimate", "projection"),
            "is_projection": asfr["year"] > 2023,
            "feature_role": np.where(asfr["year"] <= 2023, "target_component", "scenario_only"),
            "source_note": "Age-specific fertility rate; WPP ASFR converted from per 1,000 to per woman-year.",
        })[BASE_OBSERVATION_COLUMNS]
    else:
        asfr_obs = pd.DataFrame(columns=BASE_OBSERVATION_COLUMNS)

    wdi, wdi_manifest = world_bank_observations(
        start_year=start_year, end_year=end_year, timeout=timeout
    )
    observations = pd.concat(
        [wpp_long, age_observations, asfr_obs, tfr, wdi],
        ignore_index=True,
    )
    observations["year"] = pd.to_numeric(observations["year"], errors="raise").astype("int16")
    observations["value"] = pd.to_numeric(observations["value"], errors="coerce").astype("float64")
    observations = observations.dropna(subset=["iso3", "year", "indicator_code", "value"])
    observations = observations.sort_values(
        ["iso3", "year", "indicator_code", "age", "sex"], na_position="last"
    ).reset_index(drop=True)

    age_pyramid, cohort_population = population_age_tables(population)
    indicator_catalog = pd.concat([
        wpp_catalog,
        pd.DataFrame([{
            "indicator_code": "asfr_wpp2024_per_woman_year",
            "indicator_name": "Age-specific fertility rate (WPP2024)",
            "unit": "births_per_woman_year",
            "category": "fertility",
            "source_id": "un_wpp2024",
            "default_feature_role": "target_component",
        }, {
            "indicator_code": "tfr_empirical_annual_median",
            "indicator_name": "Empirical annual median total fertility rate",
            "unit": "children_per_woman",
            "category": "fertility",
            "source_id": "fertility_lab_empirical_panel",
            "default_feature_role": "target",
        }]),
        pd.DataFrame([
            {
                "indicator_code": code,
                "indicator_name": spec[0],
                "unit": spec[1],
                "category": spec[2],
                "source_id": "world_bank_wdi",
                "default_feature_role": spec[3],
            } for code, spec in WDI_INDICATORS.items()
        ]),
    ], ignore_index=True).drop_duplicates("indicator_code", keep="last")

    geo = (
        observations.groupby("iso3", as_index=False)
        .agg(geo_name=("geo_name", lambda s: next((x for x in s if isinstance(x, str) and x), "")))
    )
    source_catalog = _source_catalog()
    source_manifest = pd.DataFrame(wpp_manifest + wdi_manifest)
    source_manifest["retrieved_utc"] = pd.Timestamp.now(tz="UTC").isoformat()
    source_manifest["wpp_togo_demographic_update_applied"] = demo_update is not None

    import duckdb
    connection = duckdb.connect(str(db_path))
    try:
        for name, frame in (
            ("observations", observations),
            ("indicator_catalog", indicator_catalog),
            ("source_catalog", source_catalog),
            ("source_manifest", source_manifest),
            ("geo_dimension", geo),
            ("age_pyramid", age_pyramid),
            ("cohort_population", cohort_population),
        ):
            connection.register("_incoming", frame)
            connection.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM _incoming")
            connection.unregister("_incoming")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_obs_geo_year ON observations(iso3, year)")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_obs_indicator ON observations(indicator_code)")
        connection.execute("""
            CREATE OR REPLACE VIEW historical_predictors AS
            SELECT * FROM observations
            WHERE is_projection = FALSE AND feature_role = 'predictor'
        """)
        connection.execute("""
            CREATE OR REPLACE VIEW historical_lagged_inputs AS
            SELECT * FROM observations
            WHERE is_projection = FALSE
              AND feature_role IN ('target_proxy', 'target_component')
        """)
        connection.execute("""
            CREATE OR REPLACE VIEW target_tfr AS
            SELECT * FROM observations
            WHERE indicator_code = 'tfr_empirical_annual_median'
        """)
        counts = {
            "observations": connection.execute("SELECT COUNT(*) FROM observations").fetchone()[0],
            "countries": connection.execute("SELECT COUNT(DISTINCT iso3) FROM observations").fetchone()[0],
            "indicators": connection.execute("SELECT COUNT(DISTINCT indicator_code) FROM observations").fetchone()[0],
            "age_pyramid_rows": connection.execute("SELECT COUNT(*) FROM age_pyramid").fetchone()[0],
            "cohort_population_rows": connection.execute("SELECT COUNT(*) FROM cohort_population").fetchone()[0],
            "wpp_observations": connection.execute(
                "SELECT COUNT(*) FROM observations WHERE source_id='un_wpp2024'"
            ).fetchone()[0],
            "wdi_observations": connection.execute(
                "SELECT COUNT(*) FROM observations WHERE source_id='world_bank_wdi'"
            ).fetchone()[0],
            "empirical_tfr_observations": connection.execute(
                "SELECT COUNT(*) FROM target_tfr"
            ).fetchone()[0],
        }
    finally:
        connection.close()

    manifest = {
        "database": str(db_path),
        "created_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "schema_version": "1.0.0",
        "historical_cutoff_wpp": 2023,
        "wpp_togo_demographic_update_applied": demo_update is not None,
        "wpp_togo_exposure_update_applied": (
            raw_dir / "update_2026_01_19"
            / "WPP2024_PopulationExposureBySingleAgeSex_Medium_Update.csv"
        ).is_file(),
        "wdi_year_range": [start_year, end_year],
        "wdi_indicator_count": len(WDI_INDICATORS),
        "counts": counts,
        "database_sha256": sha256_file(db_path),
        "data_policy": (
            "Raw and normalized observations preserve source, release, estimate/projection "
            "status and feature role. Only historical_predictors is safe for direct lag-free "
            "predictor selection; historical_lagged_inputs contains fertility target proxies "
            "and ASFR components that must be shifted to prior years by the trainer."
        ),
    }
    manifest_path = db_path.with_suffix(".manifest.json")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest
