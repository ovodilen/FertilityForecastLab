"""Compressed person-state fertility microsimulation.

The model is an explicit reconstruction of the published high-level design,
not the unpublished original simulator. It uses compressed person-state groups with parity and latent behavioural/socio-economic attributes.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
import hashlib

import numpy as np
import pandas as pd

AGENT_COLUMNS = ["age", "parity", "desired", "education", "income", "housing", "urban", "behavior", "agent_count", "unit_weight", "weight"]


@dataclass(frozen=True)
class ABMConfig:
    agents_per_age: int = 64
    trend_window_years: int = 15
    trend_half_life_years: float = 12.0
    female_birth_share: float = 0.4878
    max_parity: int = 6
    beta_desired_minus_parity: float = 0.35
    beta_housing: float = 0.12
    beta_income: float = 0.04
    beta_education: float = -0.08
    beta_urban: float = -0.06
    beta_peer_parity: float = 0.03
    behavior_effects: tuple[float, float, float] = (0.0, 0.10, -0.12)
    desired_children_probabilities: tuple[float, ...] = (0.05, 0.15, 0.35, 0.30, 0.12, 0.03)
    education_probabilities: tuple[float, ...] = (0.33, 0.34, 0.33)
    income_probabilities: tuple[float, ...] = (0.33, 0.34, 0.33)
    behavior_probabilities: tuple[float, ...] = (0.40, 0.40, 0.20)
    housing_probability: float = 0.70
    urban_share: float = 0.55
    seed: int = 1234


def _replicate_seed(base_seed: int, iso3: str, origin: int, replicate: int) -> int:
    """Return a stable independent RNG seed for one country-origin-replicate stream."""
    if replicate < 0:
        raise ValueError("replicate index must be non-negative")
    key = f"{int(base_seed)}|{iso3.strip().upper()}|{int(origin)}|{int(replicate)}".encode("utf-8")
    digest = hashlib.blake2b(key, digest_size=8, person=b"FertilityABM").digest()
    return int.from_bytes(digest, byteorder="little", signed=False)


def _initial_state_seed(
    base_seed: int,
    iso3: str,
    origin: int,
    state_replicate: int = 0,
) -> int:
    """Return a stable seed for one country-origin latent-state realization.

    State replicate zero preserves the original R0-03 fixed-state seed so existing
    process-only forecasts remain exactly reproducible.
    """
    if state_replicate < 0:
        raise ValueError("state replicate index must be non-negative")
    key = f"{int(base_seed)}|{iso3.strip().upper()}|{int(origin)}|initial-state"
    if state_replicate:
        key += f"|{int(state_replicate)}"
    digest = hashlib.blake2b(key.encode("utf-8"), digest_size=8, person=b"FertilityABM").digest()
    return int.from_bytes(digest, byteorder="little", signed=False)


def _nested_process_seed(
    base_seed: int,
    iso3: str,
    origin: int,
    state_replicate: int,
    process_replicate: int,
) -> int:
    """Return a process seed nested within one latent-state realization.

    State replicate zero preserves the existing R0-03 process seed scheme.
    """
    if state_replicate < 0 or process_replicate < 0:
        raise ValueError("state and process replicate indices must be non-negative")
    if state_replicate == 0:
        return _replicate_seed(base_seed, iso3, origin, process_replicate)
    key = (
        f"{int(base_seed)}|{iso3.strip().upper()}|{int(origin)}|"
        f"state|{int(state_replicate)}|process|{int(process_replicate)}"
    ).encode("utf-8")
    digest = hashlib.blake2b(key, digest_size=8, person=b"FertilityABM").digest()
    return int.from_bytes(digest, byteorder="little", signed=False)


def _sigmoid(x):
    x = np.asarray(x, dtype=float)
    out = np.empty_like(x)
    pos = x >= 0
    out[pos] = 1.0 / (1.0 + np.exp(-x[pos]))
    exp_x = np.exp(x[~pos])
    out[~pos] = exp_x / (1.0 + exp_x)
    return out


def _logit(rate):
    rate = float(np.clip(rate, 1e-8, 1.0 - 1e-8))
    return float(np.log(rate / (1.0 - rate)))


def _cohort_parity(age: int, origin: int, fertility_rates: dict[tuple[int, int], float]) -> float:
    if age < 15:
        return 0.0
    cohort_rates = [
        fertility_rates[(origin - age + maternal_age, maternal_age)]
        for maternal_age in range(15, min(age, 50))
        if (origin - age + maternal_age, maternal_age) in fertility_rates
    ]
    if not cohort_rates:
        return min(max((age - 15) * 0.03, 0.0), 4.0)
    return float(np.clip(sum(cohort_rates), 0.0, 5.5))


def _validated_parity_lookup(
    initial_parity_distribution: pd.DataFrame,
    max_parity: int,
    origin: int,
) -> tuple[dict[int, tuple[np.ndarray, np.ndarray]], dict[str, object]]:
    required = {
        "age", "parity", "share", "iso3", "source_pop_name", "area_code",
        "source_year", "forecast_origin", "year_gap", "reference_date",
        "max_parity", "source_file", "source_file_sha256", "archive_sha256",
        "license_policy", "public_release_allowed", "top_code_policy",
    }
    missing = required - set(initial_parity_distribution.columns)
    if missing:
        raise ValueError(
            "initial_parity_distribution lacks HFD source provenance: "
            f"{sorted(missing)}"
        )
    for column in ("iso3", "source_pop_name", "area_code", "source_file"):
        values = set(initial_parity_distribution[column].astype(str).str.strip())
        if len(values) != 1 or "" in values:
            raise ValueError(f"initial parity provenance must contain exactly one non-empty {column}")
    if set(initial_parity_distribution["public_release_allowed"].astype(str).str.lower()) != {"false"}:
        raise ValueError("HFD input-derived parity data must remain local-only")
    if set(pd.to_numeric(initial_parity_distribution["max_parity"], errors="coerce").dropna().astype(int)) != {int(max_parity)}:
        raise ValueError("initial parity file max_parity does not match ABM configuration")
    for hash_column in ("source_file_sha256", "archive_sha256"):
        hashes = initial_parity_distribution[hash_column].astype(str)
        if not hashes.str.fullmatch(r"[0-9a-f]{64}").all():
            raise ValueError(f"initial parity source provenance has invalid {hash_column}")
    if initial_parity_distribution["license_policy"].astype(str).str.strip().eq("").any():
        raise ValueError("initial parity source must include its provider licensing policy")
    frame = initial_parity_distribution[["age", "parity", "share"]].copy()
    for column in ("age", "parity", "share"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    if not np.isfinite(frame[["age", "parity", "share"]].to_numpy(dtype=float)).all():
        raise ValueError("initial parity distribution must contain finite numeric values")
    if not np.equal(frame["age"], np.floor(frame["age"])).all():
        raise ValueError("initial parity ages must be integers")
    if not np.equal(frame["parity"], np.floor(frame["parity"])).all():
        raise ValueError("initial parity categories must be integers")
    recorded_origins = pd.to_numeric(
        initial_parity_distribution["forecast_origin"], errors="coerce"
    )
    if recorded_origins.isna().any() or set(recorded_origins.astype(int)) != {int(origin)}:
        raise ValueError("initial parity distribution was built for a different forecast origin")
    source_years = pd.to_numeric(
        initial_parity_distribution["source_year"], errors="coerce"
    )
    if source_years.isna().any() or set(source_years.astype(int)) != {int(origin)}:
        raise ValueError("initial parity source year must equal the forecast origin")
    if set(initial_parity_distribution["reference_date"].astype(str)) != {f"{int(origin):04d}-01-01"}:
        raise ValueError("initial parity reference date must be 1 January of the forecast origin")
    gaps = pd.to_numeric(initial_parity_distribution["year_gap"], errors="coerce")
    if gaps.isna().any() or (gaps != 0).any():
        raise ValueError("initial parity distribution must be an exact-origin snapshot")
    frame["age"] = frame["age"].astype(int)
    frame["parity"] = frame["parity"].astype(int)
    if not frame["age"].between(15, 49).all():
        raise ValueError("initial parity distribution ages must be between 15 and 49")
    if ((frame["parity"] < 0) | (frame["parity"] > max_parity)).any():
        raise ValueError(f"initial parity categories must be between 0 and {max_parity}")
    if (frame["share"] < 0).any():
        raise ValueError("initial parity shares must be non-negative")
    if frame.duplicated(["age", "parity"]).any():
        raise ValueError("initial parity distribution contains duplicate age/parity rows")
    expected_ages = set(range(15, 50))
    if set(frame["age"]) != expected_ages:
        missing_ages = sorted(expected_ages - set(frame["age"]))
        extra_ages = sorted(set(frame["age"]) - expected_ages)
        raise ValueError(
            f"initial parity distribution must cover every age 15–49; "
            f"missing={missing_ages}, extra={extra_ages}"
        )

    lookup: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for age, group in frame.groupby("age", sort=True):
        group = group.loc[group["share"] > 0].sort_values("parity")
        shares = group["share"].to_numpy(dtype=float)
        if shares.size == 0 or not np.isclose(shares.sum(), 1.0, atol=1e-8, rtol=0.0):
            raise ValueError(f"initial parity shares for age {age} must sum to one")
        lookup[int(age)] = (
            group["parity"].to_numpy(dtype=int),
            shares / shares.sum(),
        )

    metadata: dict[str, object] = {
        "source": "hfd_input_age_parity",
        "source_years": (
            sorted(initial_parity_distribution["source_year"].dropna().astype(int).unique().tolist())
            if "source_year" in initial_parity_distribution else []
        ),
        "reference_dates": (
            sorted(initial_parity_distribution["reference_date"].dropna().astype(str).unique().tolist())
            if "reference_date" in initial_parity_distribution else []
        ),
        "area_codes": (
            sorted(initial_parity_distribution["area_code"].dropna().astype(str).unique().tolist())
            if "area_code" in initial_parity_distribution else []
        ),
        "source_files": (
            sorted(initial_parity_distribution["source_file"].dropna().astype(str).unique().tolist())
            if "source_file" in initial_parity_distribution else []
        ),
        "source_file_sha256": (
            sorted(initial_parity_distribution["source_file_sha256"].dropna().astype(str).unique().tolist())
            if "source_file_sha256" in initial_parity_distribution else []
        ),
        "top_code_policy": (
            sorted(initial_parity_distribution["top_code_policy"].dropna().astype(str).unique().tolist())
            if "top_code_policy" in initial_parity_distribution else []
        ),
        "fallback_ages": "0–14 childless assumption; 50–100 current Poisson parity prior",
    }
    return lookup, metadata


def _allocate_prototype_counts(total_people: int, category_counts: np.ndarray, requested: int) -> np.ndarray:
    """Allocate at least one prototype per non-empty parity group without exceeding people."""
    counts = np.asarray(category_counts, dtype=np.int64)
    if total_people < 1 or counts.sum() != total_people or (counts <= 0).any():
        raise ValueError("parity group counts must be positive and sum to the age population")
    active = len(counts)
    prototype_total = min(total_people, max(int(requested), active))
    allocation = np.ones(active, dtype=np.int64)
    remaining = prototype_total - active
    if remaining:
        quotas = remaining * counts.astype(float) / float(total_people)
        extras = np.floor(quotas).astype(np.int64)
        extras = np.minimum(extras, counts - allocation)
        allocation += extras
        left = prototype_total - int(allocation.sum())
        fractions = quotas - np.floor(quotas)
        while left:
            capacity = counts - allocation
            eligible = np.flatnonzero(capacity > 0)
            if eligible.size == 0:
                raise AssertionError("prototype allocation exhausted person capacity")
            order = eligible[np.argsort(-fractions[eligible], kind="stable")]
            take = min(left, len(order))
            allocation[order[:take]] += 1
            fractions[order[:take]] = -1.0
            left -= take
    if allocation.sum() != prototype_total or (allocation > counts).any():
        raise AssertionError("prototype allocation did not preserve person counts")
    return allocation


def _split_people_across_prototypes(
    people: int,
    prototypes: int,
    rng: np.random.Generator,
) -> np.ndarray:
    counts = np.full(prototypes, people // prototypes, dtype=np.int64)
    remainder = people % prototypes
    if remainder:
        counts[rng.choice(prototypes, size=remainder, replace=False)] += 1
    return counts


def make_initial_agents(
    population_at_origin: pd.DataFrame,
    fertility_history: pd.DataFrame,
    origin: int,
    config: ABMConfig,
    rng: np.random.Generator,
    initial_parity_distribution: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Build compressed person-state groups from WPP population stocks.

    Each row stores an integer count of real women with one sampled latent state.
    `agents_per_age` controls the number of state prototypes per age, not the
    number of people exposed to birth/death events. Every person has unit weight.
    Person-year exposure is calculated separately during each simulated year.
    Latent attributes are generated from the explicit priors in ABMConfig; they
    are not observed microdata.
    """
    needed = {"age", "female_population_thousands"}
    if needed - set(population_at_origin.columns):
        raise ValueError(f"population_at_origin needs columns {sorted(needed - set(population_at_origin.columns))}")
    ages = pd.to_numeric(population_at_origin["age"], errors="coerce").to_numpy(dtype=float)
    stocks = pd.to_numeric(
        population_at_origin["female_population_thousands"], errors="coerce"
    ).to_numpy(dtype=float)
    if not np.isfinite(ages).all() or not np.equal(ages, np.floor(ages)).all():
        raise ValueError("population_at_origin ages must be finite integers")
    if ((ages < 0) | (ages > 100)).any() or len(np.unique(ages)) != len(ages):
        raise ValueError("population_at_origin ages must be unique values from 0 to 100")
    if not np.isfinite(stocks).all() or (stocks < 0).any():
        raise ValueError("female population stocks must be finite and non-negative")
    fertility_history = fertility_history[fertility_history["year"] <= origin].copy()
    if not {"year", "age", "asfr_per_woman_year"}.issubset(fertility_history.columns):
        raise ValueError("fertility_history must contain year, age, asfr_per_woman_year")

    # Build one lookup once. Re-filtering the full history for every
    # (synthetic age, maternal age) pair dominates the repeated ABM starts.
    fertility_rates = {}
    ordered_history = fertility_history.sort_values(["year", "age"])
    for item in ordered_history.itertuples(index=False):
        value = pd.to_numeric(item.asfr_per_woman_year, errors="coerce")
        fertility_rates[(int(item.year), int(item.age))] = 0.0 if pd.isna(value) else float(value)

    desired_values = np.arange(len(config.desired_children_probabilities))
    desired_probs = np.asarray(config.desired_children_probabilities, dtype=float)
    education_probs = np.asarray(config.education_probabilities, dtype=float)
    income_probs = np.asarray(config.income_probabilities, dtype=float)
    behavior_probs = np.asarray(config.behavior_probabilities, dtype=float)
    if config.agents_per_age < 1:
        raise ValueError("agents_per_age must be at least one")
    parity_lookup = None
    parity_metadata: dict[str, object] = {
        "source": "poisson_cohort_approximation",
        "source_years": [],
        "reference_dates": [],
        "area_codes": [],
        "source_files": [],
        "source_file_sha256": [],
        "top_code_policy": [],
        "fallback_ages": "ages 15–49 use the current Poisson cohort approximation; ages 0–14 are childless; ages 50–100 use the Poisson cohort approximation",
    }
    if initial_parity_distribution is not None:
        parity_lookup, parity_metadata = _validated_parity_lookup(
            initial_parity_distribution, config.max_parity, origin
        )

    rows = []
    for age_value, stock_thousands in zip(ages, stocks, strict=True):
        age = int(age_value)
        total_women = int(round(float(stock_thousands) * 1000.0))
        if total_women <= 0:
            continue

        if age < 15:
            n = config.agents_per_age
            person_counts = _split_people_across_prototypes(total_women, n, rng)
            lam = _cohort_parity(age, origin, fertility_rates)
            parity = np.minimum(rng.poisson(lam, size=n), config.max_parity).astype(int)
            parity[:] = 0
        elif parity_lookup is not None and 15 <= age <= 49:
            parity_values, parity_shares = parity_lookup[age]
            parity_people = np.floor(total_women * parity_shares).astype(np.int64)
            remainder = total_women - int(parity_people.sum())
            if remainder:
                order = np.argsort(
                    -(total_women * parity_shares - parity_people),
                    kind="stable",
                )
                parity_people[order[:remainder]] += 1
            if int(parity_people.sum()) != total_women or (parity_people < 0).any():
                raise AssertionError("parity allocation did not conserve the age population")
            keep = parity_people > 0
            parity_values = parity_values[keep]
            parity_people = parity_people[keep]
            prototype_counts = _allocate_prototype_counts(
                total_women, parity_people, config.agents_per_age
            )
            person_parts = [
                _split_people_across_prototypes(int(people), int(prototypes), rng)
                for people, prototypes in zip(parity_people, prototype_counts, strict=True)
            ]
            person_counts = np.concatenate(person_parts)
            parity = np.concatenate([
                np.full(int(prototypes), int(value), dtype=int)
                for value, prototypes in zip(parity_values, prototype_counts, strict=True)
            ])
            n = len(person_counts)
        else:
            # Preserve the original R0-03 Poisson initializer and its RNG draw
            # order exactly when no empirical parity distribution is available.
            n = config.agents_per_age
            person_counts = _split_people_across_prototypes(total_women, n, rng)
            lam = _cohort_parity(age, origin, fertility_rates)
            parity = np.minimum(rng.poisson(lam, size=n), config.max_parity).astype(int)

        desired = rng.choice(desired_values, size=n, p=desired_probs)
        education = rng.choice(3, size=n, p=education_probs)
        income = rng.choice(3, size=n, p=income_probs)
        housing = rng.binomial(1, config.housing_probability, size=n)
        urban = rng.binomial(1, config.urban_share, size=n)
        behavior = rng.choice(3, size=n, p=behavior_probs)
        rows.append(pd.DataFrame({
            "age": age, "parity": parity, "desired": desired, "education": education,
            "income": income, "housing": housing, "urban": urban,
            "behavior": behavior, "agent_count": person_counts,
            "unit_weight": np.ones(n, dtype=float), "weight": person_counts.astype(float),
        }))
    if not rows:
        raise ValueError("no positive female population stocks at origin")
    result = _compress(pd.concat(rows, ignore_index=True))
    result.attrs["parity_initialization"] = parity_metadata
    return result


def _compress(agents: pd.DataFrame) -> pd.DataFrame:
    agents = agents[agents["agent_count"] > 0].copy()
    if agents.empty:
        return pd.DataFrame(columns=AGENT_COLUMNS)
    keys = [column for column in AGENT_COLUMNS if column not in {"agent_count", "weight"}]
    result = agents.groupby(keys, as_index=False, observed=True)["agent_count"].sum()
    result["weight"] = result["agent_count"] * result["unit_weight"]
    return result[AGENT_COLUMNS]


def _linear_predictor(agents: pd.DataFrame, config: ABMConfig) -> np.ndarray:
    behavior_effects = np.asarray(config.behavior_effects, dtype=float)
    behavior = agents["behavior"].to_numpy(dtype=int)
    eta = (
        config.beta_desired_minus_parity * (agents["desired"].to_numpy() - agents["parity"].to_numpy())
        + config.beta_housing * (agents["housing"].to_numpy() - 0.5)
        + config.beta_income * (agents["income"].to_numpy() - 1.0)
        + config.beta_education * (agents["education"].to_numpy() - 1.0)
        + config.beta_urban * (agents["urban"].to_numpy() - 0.5)
        + behavior_effects[behavior]
    )
    urban = agents["urban"].to_numpy(dtype=int)
    education = agents["education"].to_numpy(dtype=int)
    group_code = urban * 3 + education
    weights = agents["weight"].to_numpy(dtype=float)
    parity = agents["parity"].to_numpy(dtype=float)
    overall = float(np.dot(parity, weights) / weights.sum())
    group_weight = np.bincount(group_code, weights=weights, minlength=6)
    group_parity = np.bincount(group_code, weights=parity * weights, minlength=6)
    group_means = np.divide(group_parity, group_weight, out=np.full(6, overall),
                            where=group_weight > 0)
    peer = group_means[group_code]
    return eta + config.beta_peer_parity * (peer - overall)


def _person_year_exposure_fraction(female_qx):
    """Approximate the fraction of a WPP reference-date stock contributing person-years over the next annual step.

    Deaths are assumed to occur uniformly over the year. Migration and
    within-year age-specific shocks are not represented in this approximation.
    """
    qx = np.clip(np.asarray(female_qx, dtype=float), 0.0, 1.0)
    return 1.0 - 0.5 * qx


def _birth_probability_from_asfr(asfr: float, female_qx: float) -> float:
    """Convert an annual ASFR into an event probability per woman present at the step start."""
    rate = float(np.clip(asfr, 0.0, 0.95))
    exposure_fraction = float(_person_year_exposure_fraction(female_qx))
    return float(np.clip(rate * exposure_fraction, 0.0, 1.0))


def _calibrate_intercepts(
    agents: pd.DataFrame,
    target_probabilities: dict[int, float],
    config: ABMConfig,
) -> dict[int, float]:
    """Calibrate person-state birth probabilities to exposure-adjusted age targets."""
    eta_all = _linear_predictor(agents, config)
    weights_all = agents["weight"].to_numpy(dtype=float)
    ages = agents["age"].to_numpy(dtype=int)
    intercepts = {}
    for age in range(15, 50):
        mask = ages == age
        target = float(target_probabilities.get(age, 0.0))
        if not mask.any() or target <= 0.0:
            intercepts[age] = -30.0
            continue
        if target >= 1.0:
            intercepts[age] = 30.0
            continue
        eta = eta_all[mask]
        w = weights_all[mask]
        lo, hi = -30.0, 30.0
        for _ in range(70):
            mid = (lo + hi) / 2.0
            mean = np.average(_sigmoid(mid + eta), weights=w)
            if mean < target:
                lo = mid
            else:
                hi = mid
        intercepts[age] = (lo + hi) / 2.0
    return intercepts



def scale_asfr_to_observed_tfr(
    fertility_history: pd.DataFrame, observed_tfr: pd.DataFrame, origin: int
) -> pd.DataFrame:
    """Scale WPP age schedules to empirical TFR observed on or before origin.

    The WPP age shape is retained. The annual sum of age-specific rates is
    aligned to the median observed TFR when available, with interpolation
    only between observed years and a flat carry-forward to the origin.
    """
    required_fertility = {"year", "age", "asfr_per_woman_year"}
    required_observed = {"year", "tfr"}
    if required_fertility - set(fertility_history.columns):
        raise ValueError(f"fertility_history needs {sorted(required_fertility)}")
    if required_observed - set(observed_tfr.columns):
        raise ValueError(f"observed_tfr needs {sorted(required_observed)}")

    fertility = fertility_history[fertility_history["year"] <= origin].copy()
    observed = observed_tfr[observed_tfr["year"] <= origin].copy()
    observed = observed.dropna(subset=["tfr"]).groupby("year")["tfr"].median()
    observed = observed[observed > 0]
    wpp_tfr = fertility.groupby("year")["asfr_per_woman_year"].sum(min_count=1)
    wpp_tfr = wpp_tfr[wpp_tfr > 0]
    common = observed.index.intersection(wpp_tfr.index)
    if common.empty:
        raise ValueError("no positive observed TFR values overlap the WPP age schedule")

    years = pd.Index(sorted(fertility["year"].unique()), name="year")
    target = observed.reindex(years).interpolate(method="linear", limit_area="inside")
    last_observed = int(observed.index.max())
    target.loc[target.index > last_observed] = float(observed.loc[last_observed])
    wpp_tfr = wpp_tfr.reindex(years)
    scale = (target / wpp_tfr).where(wpp_tfr > 0).fillna(1.0)
    fertility["asfr_per_woman_year"] *= fertility["year"].map(scale).fillna(1.0)
    return fertility


def calibrate_asfr_to_observed_tfr(
    fertility_history: pd.DataFrame, observed_tfr: pd.DataFrame, origin: int
) -> tuple[pd.DataFrame, str]:
    """Use empirical TFR where present; otherwise preserve the original WPP ASFR."""
    observed = observed_tfr[
        (observed_tfr["year"] <= origin)
        & (pd.to_numeric(observed_tfr["tfr"], errors="coerce") > 0)
    ]
    if observed.empty:
        return fertility_history[fertility_history["year"] <= origin].copy(), "wpp_asfr_fallback"
    return scale_asfr_to_observed_tfr(fertility_history, observed, origin), "empirical_tfr"


def _trend_by_age(history: pd.DataFrame, origin: int, config: ABMConfig) -> tuple[dict[int, float], dict[int, float]]:
    rates, slopes = {}, {}
    lower = origin - config.trend_window_years + 1
    for age in range(15, 50):
        part = history[(history["age"] == age) & (history["year"].between(lower, origin))]
        part = part.dropna(subset=["asfr_per_woman_year"]).sort_values("year")
        part = part[part["asfr_per_woman_year"] > 0]
        exact = history[(history["age"] == age) & (history["year"] == origin)]
        if exact.empty:
            rates[age] = 0.0
            slopes[age] = 0.0
            continue
        base = float(exact.iloc[-1]["asfr_per_woman_year"])
        rates[age] = float(np.clip(base, 0.0, 0.95))
        if len(part) >= 5:
            slope = float(np.polyfit(part["year"].to_numpy(float),
                                     np.log(part["asfr_per_woman_year"].to_numpy(float)), 1)[0])
            slopes[age] = float(np.clip(slope, -0.08, 0.08))
        else:
            slopes[age] = 0.0
    return rates, slopes


def _group_birth_events(
    rng: np.random.Generator,
    person_counts: np.ndarray,
    probabilities: np.ndarray,
) -> np.ndarray:
    """Draw births across all real women in each compressed state group."""
    return rng.binomial(
        np.asarray(person_counts, dtype=np.int64),
        np.clip(probabilities, 0.0, 1.0),
    )


def simulate_replicate(
    fertility_history: pd.DataFrame,
    population_at_origin: pd.DataFrame,
    mortality_at_origin: pd.DataFrame,
    origin: int,
    horizon: int,
    config: ABMConfig,
    seed: int,
    mortality_projection: pd.DataFrame | None = None,
    initial_agents: pd.DataFrame | None = None,
    initial_parity_distribution: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Simulate one path conditional on a fixed latent population state."""
    rng = np.random.default_rng(seed)
    agents = (
        initial_agents.copy()
        if initial_agents is not None
        else make_initial_agents(
            population_at_origin, fertility_history, origin, config, rng,
            initial_parity_distribution=initial_parity_distribution,
        )
    )
    base_rates, slopes = _trend_by_age(fertility_history, origin, config)

    mortality = mortality_at_origin.set_index("age")["female_qx"].to_dict()
    origin_qx = np.array([float(np.clip(mortality.get(age, mortality.get(100, 0.0)), 0.0, 1.0))
                         for age in range(101)])
    origin_probabilities = {
        age: _birth_probability_from_asfr(base_rates.get(age, 0.0), origin_qx[age])
        for age in range(15, 50)
    }
    intercepts = _calibrate_intercepts(agents, origin_probabilities, config)
    projected_qx = None
    if mortality_projection is not None:
        required = {"year", "age", "female_qx"}
        if required - set(mortality_projection.columns):
            raise ValueError(f"mortality_projection needs {sorted(required)}")
        projected_qx = {
            int(year): group.set_index("age")["female_qx"].to_dict()
            for year, group in mortality_projection.groupby("year")
        }
    results = []

    for step in range(1, horizon + 1):
        year = origin + step
        qx = origin_qx.copy()
        if projected_qx is not None and year in projected_qx:
            year_qx = projected_qx[year]
            qx = np.array([float(np.clip(year_qx.get(age, year_qx.get(100, origin_qx[age])),
                                         0.0, 1.0)) for age in range(101)])
        ages = agents["age"].to_numpy(dtype=int)
        agent_counts = agents["agent_count"].to_numpy(dtype=np.int64)
        unit_weights = agents["unit_weight"].to_numpy(dtype=float)
        weights = agent_counts * unit_weights
        at_risk = (ages >= 15) & (ages <= 49)
        exposure_fraction = _person_year_exposure_fraction(qx[ages[at_risk]])
        exposure = np.bincount(
            ages[at_risk],
            weights=weights[at_risk] * exposure_fraction,
            minlength=101,
        )
        eta = _linear_predictor(agents, config)
        probability = np.zeros(len(agents), dtype=float)
        damped_years = config.trend_half_life_years * (
            1.0 - np.exp(-step / config.trend_half_life_years)
        )
        for age in range(15, 50):
            age_mask = ages == age
            base = base_rates.get(age, 0.0)
            if not age_mask.any() or base <= 0.0:
                continue
            future_rate = base * np.exp(slopes.get(age, 0.0) * damped_years)
            base_probability = origin_probabilities[age]
            future_probability = _birth_probability_from_asfr(future_rate, qx[age])
            if base_probability <= 0.0 or future_probability <= 0.0:
                continue
            alpha = (
                intercepts.get(age, -30.0)
                + _logit(future_probability)
                - _logit(base_probability)
            )
            probability[age_mask] = _sigmoid(alpha + eta[age_mask])

        birth_person_counts = np.zeros(len(agents), dtype=np.int64)
        if at_risk.any():
            birth_person_counts[at_risk] = _group_birth_events(
                rng, agent_counts[at_risk], probability[at_risk]
            )
        births_by_age = np.bincount(
            ages[at_risk],
            weights=birth_person_counts[at_risk],
            minlength=101,
        )
        age_asfr = np.divide(births_by_age, exposure, out=np.zeros(101), where=exposure > 0)
        tfr = float(age_asfr[15:50].sum())

        # Split each compressed state group into people with and without a birth.
        no_birth_counts = agent_counts - birth_person_counts
        no_births = agents.loc[no_birth_counts > 0].copy()
        no_births["agent_count"] = no_birth_counts[no_birth_counts > 0]
        no_births["weight"] = no_births["agent_count"] * no_births["unit_weight"]

        birth_mask = birth_person_counts > 0
        mothers_who_gave_birth = agents.loc[birth_mask].copy()
        mothers_who_gave_birth["agent_count"] = birth_person_counts[birth_mask]
        mothers_who_gave_birth["weight"] = (
            mothers_who_gave_birth["agent_count"] * mothers_who_gave_birth["unit_weight"]
        )
        mothers_who_gave_birth["parity"] = np.minimum(
            mothers_who_gave_birth["parity"].to_numpy(int) + 1, config.max_parity
        )

        # A sampled subset of birth events becomes female newborn agents.
        newborn_counts = rng.binomial(
            mothers_who_gave_birth["agent_count"].to_numpy(dtype=np.int64),
            config.female_birth_share,
        )
        newborns = mothers_who_gave_birth.loc[newborn_counts > 0].copy()
        newborns["agent_count"] = newborn_counts[newborn_counts > 0]
        newborns["weight"] = newborns["agent_count"] * newborns["unit_weight"]
        newborns["age"] = 0
        newborns["parity"] = 0

        # Draw survival for all represented people, then age survivors into
        # the next annual census.
        agents = pd.concat([no_births, mothers_who_gave_birth], ignore_index=True)
        ages_now = agents["age"].to_numpy(dtype=int)
        survival = 1.0 - qx[ages_now]
        agents["agent_count"] = rng.binomial(
            agents["agent_count"].to_numpy(dtype=np.int64), survival
        )
        agents = agents[agents["agent_count"] > 0].copy()
        agents["weight"] = agents["agent_count"] * agents["unit_weight"]
        agents["age"] = np.minimum(agents["age"].astype(int) + 1, 100)

        newborns["agent_count"] = rng.binomial(
            newborns["agent_count"].to_numpy(dtype=np.int64), np.sqrt(1.0 - qx[0])
        )
        newborns = newborns[newborns["agent_count"] > 0].copy()
        newborns["weight"] = newborns["agent_count"] * newborns["unit_weight"]
        newborns["age"] = 1
        agents = pd.concat([agents, newborns], ignore_index=True)
        agents = _compress(agents)
        results.append({"year": year, "tfr": tfr, "births": float(births_by_age.sum()),
                        "female_exposure_15_49": float(exposure[15:50].sum())})
    return pd.DataFrame(results)


def forecast_country(
    fertility_history: pd.DataFrame,
    population_at_origin: pd.DataFrame,
    mortality_at_origin: pd.DataFrame,
    origin: int,
    horizon: int = 77,
    replicates: int = 20,
    config: ABMConfig | None = None,
    iso3: str = "UNK",
    loc_id: int | None = None,
    mortality_projection: pd.DataFrame | None = None,
    initial_parity_distribution: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Run process replicates conditional on one fixed country-origin latent state."""
    config = config or ABMConfig()
    initial_rng = np.random.default_rng(_initial_state_seed(config.seed, iso3, origin))
    initial_agents = make_initial_agents(
        population_at_origin, fertility_history, origin, config, initial_rng,
        initial_parity_distribution=initial_parity_distribution,
    )
    runs = []
    for rep in range(replicates):
        seed = _replicate_seed(config.seed, iso3, origin, rep)
        one = simulate_replicate(
            fertility_history, population_at_origin, mortality_at_origin,
            origin, horizon, config, seed, mortality_projection,
            initial_agents=initial_agents,
        )
        one["replicate"] = rep
        runs.append(one)
    draws = pd.concat(runs, ignore_index=True)
    summary = draws.groupby("year")["tfr"].agg(
        median="median", mean="mean", q025=lambda x: x.quantile(0.025),
        q10=lambda x: x.quantile(0.10), q90=lambda x: x.quantile(0.90),
        q975=lambda x: x.quantile(0.975),
    ).reset_index()
    summary["model"] = "ABM-reconstruction"
    summary["iso3"] = iso3
    summary["loc_id"] = loc_id
    summary["origin"] = origin
    summary["replicates"] = replicates
    summary.attrs["parity_initialization"] = initial_agents.attrs.get(
        "parity_initialization",
        {"source": "poisson_cohort_approximation"},
    )
    return summary[["model", "iso3", "loc_id", "origin", "year", "q025", "q10", "median",
                   "q90", "q975", "mean", "replicates"]]



def _forecast_country_task(task):
    key, forecast_args = task
    return key, forecast_country(*forecast_args)


def forecast_countries(tasks, workers: int = 1):
    """Run independent country forecasts in parallel without changing their RNG streams.

    Results preserve task order. Each country-origin-replicate has its own stable
    seed, so worker count does not affect the simulated draws.
    """
    tasks = list(tasks)
    if workers < 1:
        raise ValueError("workers must be at least 1")
    if workers == 1 or len(tasks) < 2:
        return [_forecast_country_task(task) for task in tasks]
    with ProcessPoolExecutor(max_workers=min(workers, len(tasks))) as executor:
        return list(executor.map(_forecast_country_task, tasks, chunksize=1))
