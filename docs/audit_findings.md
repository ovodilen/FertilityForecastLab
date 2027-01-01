# Scientific audit findings

**Audit date:** 2027-01-01  
**Audited revision:** `main` at `eb27810bdba7328776044db3dd63399d977dae20`  
**Scope:** source tree, model specifications, training/evaluation code, benchmark reports and current GitHub Actions state. This is a source review and artifact review; it is not a complete independent rerun of every raw-data pipeline.

Each finding is linked to the roadmap in `/ROADMAP.md`. Status is explicit: OPEN, IN PROGRESS or FIXED ON MAIN. A code fix can be complete while its broader scientific acceptance gate remains open.

## Executive assessment

The repository has a strong engineering foundation: pinned external references, source manifests, data hashes, explicit leakage checks, common-cohort comparisons, country-cluster resampling, and careful license handling. The leading point-forecast evidence currently favours PooledSplineQR and NeuralTFR in the full historical benchmark; the derived FertilityForecastStack is promising but has not established a robust advantage. FertilityFusionNet is an experimental architecture, not yet a demonstrated improvement. ABM is a fertility-focused reconstruction and must not be described as a complete demographic digital twin.

Successful CI establishes software checks, not scientific validity. Current documentation also contains older benchmark snapshots and should always identify the run SHA and evaluation cohort.

## Findings and required corrections

### F-01 — Initial ABM population stock is initialized from exposure
**Roadmap:** R0-02  
**Severity:** Critical  
**Evidence:** `src/fertility_lab/abm.py`, `make_initial_agents()` converts `female_exposure_thousands` into represented women. The code then advances those weighted representatives through survival and ageing.  
**Issue:** female person-year exposure is a denominator/rate measure, not automatically a point-in-time population stock. It may approximate an average population under specific assumptions, but the model must not silently equate the two, particularly where migration and within-year population change matter.  
**Implementation merged:** PR #47 imports WPP female population stocks separately from person-year exposure; PR #48 adds fail-closed checks for missing/negative stocks and invalid age rows. Initial agents are initialized from stock; simulated person-years use the midpoint-mortality approximation `stock × (1 - qx/2)`, and birth-event probabilities are calibrated to that same exposure fraction. The first matched five-country pilot is recorded in `reports/pilot/r0-02-stock-exposure-correction.md`: MAE changed 0.282842 → 0.286600, while 95% coverage changed only 63.11% → 64.89%; this is not a forecast-performance improvement and intervals remain under-calibrated. **Scientific acceptance still requires:** full historical/modern/long-run reruns on corrected code; comparison of simulated person-years against WPP exposure; births/deaths/cohort accounting; Lexis-consistent age transitions and migration. This finding remains OPEN until those validation gates pass.

### F-02 — ABM stochastic events operate on weighted representatives
**Roadmap:** R0-03  
**Severity:** Critical  
**Evidence:** the pre-R0-03 implementation sampled one event per weighted representative and expanded the result by `unit_weight`; the number of prototypes per age therefore controlled how many event trials represented the whole population.  
**Issue:** a single stochastic event could represent many women. This made birth/death variance depend on an arbitrary prototype count rather than the number of people at risk. Increasing replicate count only reduced Monte Carlo error; it did not repair the event unit.  
**Implementation merged:** PR #50 installs compressed person-state groups with exact integer people counts and unit weights; births/deaths are binomial over people, and the sampled latent-state population is held fixed across inner process replicates. PR #52 adds the first nested state/process uncertainty engine. The five-country process-only pilot shows MAE 0.286600 → 0.269764, but 80%/95% coverage collapses to 0.44%/1.33%; country-macro MAE delta is −0.016837 with five-cluster 95% interval [−0.035951; +0.002462], so point improvement is not established. The nested outer-state component is generated from generic global synthetic priors and the approximate parity initializer; it is prior-induced sensitivity, not empirically calibrated uncertainty in actual country parity/behavioural composition. **Scientific acceptance still requires:** finish the 8/16/32/64/128 prototype experiment; calibrate parity and latent-state distributions from harmonized country-specific data; compare event variance with observed births/deaths; establish total predictive interval calibration on untouched global/rolling-origin cohorts; add behavioural-parameter, hyperprior, measurement/data-vintage, migration and structural uncertainty. See `reports/pilot/r0-03-person-count-events.md` and `docs/abm_uncertainty_decomposition.md`. This finding remains OPEN.

### F-03 — Parity initialization is a rough reconstruction, not an observed parity distribution
**Roadmap:** R0-03, R3-01  
**Severity:** High  
**Evidence:** `_cohort_parity()` approximates parity from accumulated period ASFR and `make_initial_agents()` samples a Poisson count, clipped at max parity.  
**Issue:** a mean/accumulated rate does not identify the distribution of women by parity. A Poisson law can misrepresent zero-child shares and high-parity tails; it also omits differential exposure, mortality, migration and birth spacing.  
**Implementation in progress:** a local-only HFD input importer now reads `XXXparity.txt`, preserves source `PopName` and requires an explicit mapping to WPP ISO3 and HFD Area. It accepts only 1 January point-in-time, one-year age-classified, Access=O/LDB=1 records for ages 15–49; parity counts must sum to the age-specific `TOT` control. Exposure rows, unknown/confidential parity mass, ambiguous intervals, incomplete age coverage and mismatched totals fail closed. Same-calendar-year snapshots are required by default; stale distributions are not silently carried forward. Open-ended parity is collapsed to `max_parity` and is recorded as an assumption. The derived distribution is local-only under `data/local/hfd/`; raw HFD input and derivatives are excluded from Git/public artifacts because input files inherit provider-specific licences. The optional distribution is now accepted by single-country, backtest, scenario, prototype/replicate sensitivity and nested uncertainty runners. Countries/origins without an imported matching file explicitly retain the Poisson cohort approximation and outputs record this fallback. See `docs/hfd_parity_initialization.md`. **Still required:** build actual registered HFD parity distributions, verify territorial/age coverage and source years, quantify fallback coverage, stress-test top-coding, calibrate cohorts/parity transitions and evaluate matched untouched backtests. This finding remains OPEN until those empirical validations pass.

### F-04 — ABM behavioural priors are mostly generic and fixed across countries
**Roadmap:** R0-03, R3-01  
**Severity:** High  
**Evidence:** `configs/abm_priors.json` assigns global probabilities for desired family size, education, income, housing and behaviour, with fixed coefficients. The current model documentation correctly says these are latent priors, not observed microdata.  
**Issue:** countries with very different socioeconomic, cultural, institutional and fertility-transition histories receive essentially the same latent prior distributions. Calibrating intercepts to the observed ASFR does not identify the behavioural mechanisms or their future evolution.  
**Correction:** estimate country/region-specific hierarchical priors and transition parameters from harmonized microdata or published aggregates. Separate observed covariates from latent variables, carry uncertainty, and test out-of-country transfer.

### F-05 — ABM long-run trend damping does not provide a complete fertility-transition mechanism
**Roadmap:** R2-02  
**Severity:** High  
**Evidence:** `_trend_by_age()` estimates recent age-specific log-ASFR slopes, clips them, and damps future trend changes using a half-life.  
**Issue:** this is a useful trend scenario, but not a full model of transition phases, post-transition fertility, tempo shifts, reversals or country-specific long-run levels. Its long-run output can diverge materially from BayesTFR and IHME.  
**Correction:** add phase-aware long-run level and transition models as separate, testable alternatives. Calibrate them on rolling historical origins and report scenario sensitivity rather than treating one path as established.

### F-06 — Empirical TFR panel uses annual medians across heterogeneous sources
**Roadmap:** R0-01  
**Severity:** Critical  
**Evidence:** `scripts/prepare_empirical_tfr.py` aggregates country/location/year reports by median; `src/fertility_lab/evaluation.py` independently applies an annual median to observations.  
**Issue:** source mix, registration completeness, reference population, territorial coverage, provisional status and methodology can differ. The median is robust to extreme values, but it does not resolve systematic measurement bias or source switching over time.  
**Correction:** preserve source-level rows and status; create a source-quality and measurement-error model. Keep a documented baseline median for comparability, but compare it with source-specific and latent-truth alternatives.

### F-07 — Period TFR is the only supervised target of the first FFN
**Roadmap:** R1-01, R1-02  
**Severity:** High  
**Evidence:** `docs/fertility_fusion_net.md`, `src/fertility_lab/ffn_training.py` train residual changes in period TFR; the documentation notes no coupled ASFR decoder.  
**Issue:** TFR alone does not identify the age schedule, timing (tempo), parity progression or absolute birth count. An accurate TFR forecast can still produce wrong births if the women-at-risk exposures or ASFR age profile are wrong.  
**Correction:** make single-age ASFR the coherent forecast target; derive TFR from its sum. Forecast births using matching exposures. Add parity and cohort targets as distinct, separately evaluated estimands.

### F-08 — Historical backtests are origin-cut pseudo-real-time, not exact vintage-matched
**Roadmap:** R1-03  
**Severity:** High  
**Evidence:** `docs/evaluation_protocol.md`, `docs/training_panel.md` and benchmark reports explicitly disclose current revised WPP/WDI/empirical histories clipped by calendar year.  
**Issue:** later revisions can embody information unavailable at the historical origin, even when future calendar-year rows are excluded.  
**Correction:** archive source vintages and reproduce the information set that would have been available at each origin. Keep current-vintage pseudo-real-time results as a separate benchmark.

### F-09 — Historical origin diversity is limited
**Roadmap:** R1-04  
**Severity:** High  
**Evidence:** main historical comparison uses origins 1995, 2000 and 2006.  
**Issue:** many country-year rows do not substitute for independent time regimes. Fertility transition phases, crisis periods and policy changes are underrepresented.  
**Correction:** expand rolling origins and evaluate multiple non-overlapping forecast windows, with repeated country-held-out splits and regime-stratified results.

### F-10 — Proper probabilistic evaluation is not uniform across candidate methods
**Roadmap:** R1-05, R2-03  
**Severity:** High  
**Evidence:** `src/fertility_lab/evaluation.py` reports several quantile losses and Winkler intervals, while model-specific reports use differing central functionals and uncertainty definitions.  
**Issue:** interval coverage alone is insufficient; ensemble quantile barycenters are not exact mixture quantiles, ABM process intervals omit major sources of uncertainty, and a mean forecast is not interchangeable with a median.  
**Correction:** standardize a probabilistic scorecard using pinball loss, WIS and/or CRPS where distributions are available; report PIT/quantile reliability, interval width, calibration by lead and country, and central-functional metadata.

### F-11 — FertilityForecastStack has only limited evidence of robust superiority
**Roadmap:** R2-03  
**Severity:** High  
**Evidence:** `docs/fertility_forecast_stack.md` reports two rolling test origins and a deterministic 20% country holdout. Several paired confidence intervals versus NeuralTFR/PooledSplineQR include zero.  
**Issue:** weights are learned using country-balanced MAE; this does not ensure optimal probabilistic calibration. A small set of origins and one holdout split is insufficient for a global winner claim.  
**Correction:** retain research-candidate status. Add repeated temporal origins and country partitions, optimize distribution scores separately from point MAE, and evaluate all methods on a strict common cohort.

### F-12 — FertilityFusionNet has not demonstrated incremental value
**Roadmap:** R2-04  
**Severity:** High  
**Evidence:** checked-in comparison reports higher MAE for full FFN than leading external baselines on a shared historical subset; the training protocol itself requires beating persistence and static-only ablation.  
**Issue:** four-branch architectural complexity is not itself evidence of forecast skill. The comparison also needs identical training origins/information sets for a definitive conclusion.  
**Correction:** retain as experimental. Require full-vs-static-vs-persistence and leading external baselines on the same origin, target, countries and feature vintage, plus repeated seeds and cluster uncertainty.

### F-13 — Long-run scenario outputs are not accuracy validation
**Roadmap:** R2-02, R2-05  
**Severity:** High  
**Evidence:** `docs/long_run_scenario.md` correctly describes 2100 as a scenario comparison, not a validated accuracy contest.  
**Issue:** long-run divergence is sensitive to different model origins, assumptions, mortality treatment and uncertainty constructions.  
**Correction:** publish assumption-conditioned scenarios, sensitivity decomposition and cohort-component accounting; do not rank models on 2100 medians.

### F-14 — Documentation contains historical snapshots that can be mistaken for current status
**Roadmap:** R0-05, R2-05  
**Severity:** Medium  
**Evidence:** README/STATUS include results from earlier workflow runs, while newer main commits and workflows have since been added.  
**Issue:** readers can confuse a successful older run or earlier sample with the newest benchmark.  
**Correction:** include run SHA, run ID, source vintage, common-cohort size and retrieval date next to every published result. Update status docs when new artifacts become authoritative.

### F-15 — 2026 births cannot yet be summarized as a worldwide actual-vs-forecast error
**Roadmap:** R0-05  
**Severity:** Critical  
**Evidence:** as of 2027-01-01, national agencies have published only partial-year, provisional or rolling-12-month 2026 counts. UN WPP2024 2026 figures are medium-variant projections.  
**Issue:** no complete, harmonized, worldwide 2026 actual birth total is available at this date. Comparing country partial totals directly with annual projections would be invalid.  
**Correction:** store each official observation with exact dates and status; nowcast annual totals only where same-period prior-year counts and prior-year full-year actuals are available. Keep a country coverage denominator and publish a global deviation only after sufficiently complete, definition-compatible actuals are available.

### F-16 — Current-run pilot artifacts can include stale checked-in reports
**Roadmap:** R1-07  
**Severity:** High  
**Evidence:** data-pilot run `53055992106` (ABM stock/exposure correction, commit `19585ace329e893fd182121d413776a4d7ce496b`) generated a fresh `reports/pilot/README.md` with ABM MAE 0.2866, but the same uploaded artifact also contained legacy `paired_comparisons_v02.csv`, `country-mae-v02.csv` and `v0.2-representative-agent-results.md` from earlier snapshots. The README and the co-packaged legacy files therefore described different runs and different ABM results.  
**Issue:** a user downloading the workflow artifact could combine the new model score with a stale country table or stale paired comparison and believe all outputs describe one experiment. This defeats the source-manifest and reproducibility guarantees even when the code and CI pass.  
**Correction:** generate country-level scores from the exact common-cohort forecast frame in the same run; use an explicit artifact allowlist of freshly generated outputs; keep historical reports in their documented repository location but do not upload them as if they were current-run outputs. Add tests for the country-score generator and a CI/workflow check that the artifact list contains only the current run's outputs. Fixed by PR #49: the pilot artifact upload now uses an explicit run-scoped allowlist, and the downloaded artifact from run `53056980563` was inspected; it contains only files regenerated by that run. **Status: fixed on main.**

### F-17 — Pilot report hard-coded the pre-R0-03 event semantics
**Roadmap:** R1-07  
**Severity:** High  
**Evidence:** data-pilot run `53058405979`, revision `4a99c461a722265e15db5be6eb38921e7c114f1f`, generated forecasts with the R0-03 person-count event implementation and fixed country-origin latent state. The exact source at that revision contains `_group_birth_events`, integer real-person `agent_count`, and `initial_agents` reused across process replicates. However, the generated `reports/pilot/README.md` incorrectly described the run as the pre-R0-03 weighted-representative event mechanism because `scripts/summarize_pilot.py` had hard-coded legacy prose.  
**Issue:** the forecast data and run revision were correct, but report prose assigned the wrong model semantics. This can invalidate scientific interpretation even when the artifact hashes and CI are correct.  
**Correction:** the report generator requires explicit `--abm-event-semantics` and `--initial-state-policy` inputs and generates method/uncertainty descriptions from those values. The `data-pilot` workflow passes `person-count` and `fixed-country-origin`; tests cover both legacy and current labels. Corrective run `53059647563` passed these flags; artifact `18368083928` was downloaded and inspected. Its README correctly identifies the implementation, and its `forecasts/abm_backtest.csv` is byte-identical to the first pilot output (SHA-256 `ecaff1e3a4aef6996bd21319487b0707cfbb819002cc9cc106ad1a1683d64ec5`). **Status: FIXED ON MAIN by PR #50** (merge commit `89d0e8ae58ec7e4c5e059227caab898534272e6c`).

### F-18 — Russia ABM source-sensitivity report mislabels the R0-03 implementation
**Roadmap:** R1-07, R0-04  
**Severity:** High  
**Evidence:** PR validation run `53061414860`, artifact `18370301832`, produced four Russia forecasts with the R0-03 person-count event implementation and fixed country-origin latent state. The forecast intervals are very narrow (mean q90−q10 widths across 2024–2036: native WPP 0.003321, native HSE 0.003240, HSE level-matched 0.003220, legacy WPP+empirical 0.003404 TFR). However, the generated `reports/russia-abm-2036/README.md` still said that initial agents used WPP person-year exposure and called each row a weighted representative; the uncertainty paragraph also did not describe fixed-state process-only intervals.  
**Issue:** the source-sensitivity results are scientifically interpretable only if the population-stock, person-year and stochastic event definitions are described correctly. The report's hard-coded prose was stale after R0-02/R0-03, creating the same report/data mismatch as F-17.  
**Correction:** the Russian report generator requires explicit event semantics, initial-state policy and prototype count; the workflow passes `person-count`, `fixed-country-origin` and 32. It describes WPP population stocks separately from simulated person-years (`stock × (1 − qx/2)`), labels the latent-state prototypes, states that births/survival are binomial person-count draws, and reports process-only interval widths and omitted uncertainty sources. The duplicate `load_config` definition in the prototype-sensitivity script was removed and guarded by a regression test. The corrected Russia run [53106825358](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53106825358), artifact [18387963801](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53106825358/artifacts/18387963801), was downloaded and inspected. **Status: FIXED ON MAIN by PR #51** (merge commit `8ff56bfe0b6fb5b259b1ff1b3e6e7afdfb247d54`).

## Existing strengths to preserve

- Source manifests, checksums and pinned external reference commits.
- Explicit separation of WPP, HSE/RFD, HFC, NES and IHME licence restrictions.
- Common-cohort comparisons and country-cluster rather than row bootstrap.
- Honest distinction between pseudo-real-time backtests and strict vintage reconstruction.
- Explicit model passports and central-functional/uncertainty definitions.
- Tests that prevent future target rows from entering training features.

## Audit update protocol

When a finding is fixed:
1. change its status and reference the implementation commit/PR;
2. add a regression test for the failure mode;
3. rerun the scientific workflow that exercises the affected pathway;
4. publish before/after metrics on the same untouched cohort;
5. retain old output as an audit baseline rather than silently overwriting it.

No item above is considered fixed by this documentation change.
