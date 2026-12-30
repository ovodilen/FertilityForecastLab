# NeuralTFR refresh on recent fertility observations

## Goal and model definition

This experiment preserves the published NeuralTFR implementation and architecture, but trains a fresh set of weights using observed annual TFR data through the 2025 calendar year. The upstream implementation is pinned to commit 376fb7611a368f9e79d739a36612981cc35e77d7 and checked out as an external dependency; its source is not copied into this repository.

The GRU model consumes 12 annual TFR observations and predicts 15 future years, reporting five quantiles (2.5%, 10%, 50%, 90%, 97.5%). The new forecast origin is 2025, so the direct forecast is 2026-2040. The original origin-2023 model remains unchanged as a reference vintage.

## Annual training data

The pinned upstream panel had 71 raw country/area observations for 2024 and 10 for 2025, with no annual TFR observations for 2026. Its source panel combines the UN Empirical Portal with national and international sources; source labels are retained by the upstream dataset.

The refresh adds:
- HFC calendar-year TFR observations for 2024-2025, all birth orders, females;
- public national TFR releases for 2024-2025, with source, method/status, publication date, and URL retained in `data/sources/fertility_national_2025_tfr.csv`.

The national supplement currently covers:
- 2024: Australia 1.481, Canada 1.26, France 1.61, Italy 1.18, New Zealand 1.57;
- 2025: Australia 1.497, Canada 1.26, France 1.56, Indonesia 2.13, Italy 1.14, Japan 1.14, South Korea 0.80, New Zealand 1.55.

France and Italy 2025 values are provisional/published estimates. Indonesia's value comes from the 2025 Intercensal Population Survey (SUPAS), so it is explicitly marked as survey-based rather than register-based. Australia’s 2025 value is final; Japan's and South Korea's 2025 values are final national vital-statistics releases. Each source row retains its own status and method. The pipeline does not relabel survey or provisional estimates as final vital-registration data.

The HFC extraction retains only:
- calendar-year values (AgeDef=ACY);
- one-year periods (Year1=Year2);
- 2024 or 2025;
- positive TFR values.

It preserves the HFC area code, source collection, source type, reference code, notes, and source filename in a local audit extract. Exact duplicate country-year-TFR values already present in the pinned NeuralTFR panel or national supplement are not counted twice. HFC note code 10 records remain in the local audit extract but are excluded from the training panel. Other HFC notes, including provisional-data and territory-coverage notes, are preserved and must be considered when interpreting the data.

Only exact ISO3 matches to the WPP2024 mapping are fed to NeuralTFR. Non-matching HFC areas are kept in the source audit rather than silently mapped to a larger territory. The panel is strictly capped at 2025; no projected WPP values, partial 2026 counts, or future observations enter training.

HFC is a heterogeneous supplement to HFD: it may contain official vital statistics, surveys and research reconstructions. The HFC itself warns that comparability and reliability can be lower than HFD. Its FAQ permits use and local retention, but requires written permission to republish parts of its data. Consequently:
- the HFC raw archive, derived HFC rows and the merged training panel are downloaded/created only in the temporary training environment;
- neither HFC records nor the merged country-year training panel are committed or uploaded as workflow artifacts;
- the project retains the source URL, date, archive hash, aggregate coverage counts and filtering rules;
- trained model outputs and aggregate reports are retained with HFC attribution.

The HFD's own derived indicators are published under CC BY 4.0, but original input data on country pages remain under their providers' terms and may not be republished without permission. The refresh therefore obtains recent HFD/HFC series through the HFC runtime download and does not copy source tables into the public repository.

## 2026 data: monitoring only, not annual TFR training targets

`data/sources/fertility_2026_partial.csv` stores recent 2026 indicators with their actual reference periods:
- France: provisional monthly live births, January-October 2026 (INSEE);
- Poland: preliminary monthly births, January-September 2026 (Statistics Poland); published values are rounded to 0.1 thousand;
- Japan: September 2026 registrations (59,194), January-September cumulative registrations (523,304), and rolling 12-month registrations (704,049). These MHLW rapid counts are provisional registration counts, not the definitive resident-birth count;
- Taiwan: household-registration live births for September (7,704) and November (7,923), and 23,102 births in July-September;
- New Zealand: latest found rolling 12-month TFR of 1.52 and 56,325 registered births for the year ended September 2026, plus the comparable year ended September 2025. June-period values are also retained separately.

These series are not interchangeable. In particular, a rolling 12-month TFR is not a calendar-year TFR, monthly birth counts do not give TFR without age-specific female exposure denominators, and administrative registration counts may use different population coverage from resident-birth series. They are retained for monitoring and later nowcasting, but are not fed to NeuralTFR as year-2026 annual TFR.

The HFD Short-Term Fertility Fluctuations database is a useful monthly source and is CC BY 4.0, but its latest published availability table is dated 2 March 2026 and generally ends in 2025. Eurostat monthly live-birth dataset demo_fmonth was last updated 30 September 2026 and currently has coverage through 2025. Neither provides a full 2026 annual TFR.

## Same-origin pooled spline benchmark

The NeuralTFR refresh workflow also fits the pooled spline quantile-regression baseline from the pinned NeuralTFR paper implementation. It runs only after the combined HFC/national panel has been built and uses that exact same local refreshed panel, with the same origin=2025 and direct horizon 2026–2040 as NeuralTFR-2025.

The implementation is imported from baselines/regression.py at pinned upstream commit 376fb7611a368f9e79d739a36612981cc35e77d7; no local reimplementation is substituted. The paper's selected settings are preserved: 12-year history, three most recent annual changes, nine decile knots per predictor, second-difference penalty lambda=0.1, 4,000 full-batch Adam steps, learning rate 0.05, two PyTorch threads and the same five quantiles. The fitted coefficient file is saved as models/pooled-spline-2025/forecast_2025.npz; its manifest records the training-panel, forecast and model hashes and the exact hyperparameters.

reports/neuraltfr-refresh/neural_vs_spline_2025.csv compares the NeuralTFR-2025 and PooledSplineQR-2025 median paths and interval widths on their exact common country-year cohort. The yearly summary records the common coverage and average differences. This is a same-origin forecast-path comparison, not an accuracy ranking: observed TFR for 2026–2040 is not yet available. The model checkpoint and forecasts are retained in the Actions artifact; the restricted HFC archive, individual HFC records and merged training panel are not published.

**Checkpoint and artifact safety.** The workflow now uploads its model/results artifact before attempting to commit checkpoints to the feature branch. The Git commit step rebases onto the latest remote branch and retries the push up to three times. If that optional repository push still fails, the workflow keeps the already-uploaded artifact available rather than losing the trained weights and reports. The NeuralTFR seed checkpoints and PooledSplineQR coefficient file are both present in the artifact; repository persistence is a second copy, not the only copy.

## Reproduction

The workflow `.github/workflows/neuraltfr-refresh.yml`:
1. checks out the pinned NeuralTFR source and its original panel;
2. downloads the HFC TFR/MAB pooled archive into the ephemeral training environment;
3. constructs and audits the 2025-cutoff panel locally;
4. trains 10 independent seeds (1234-1243) from scratch at origin 2025;
5. writes 2026-2040 country forecasts and compares the 2026-2038 paths against the original origin-2023 forecasts;
6. fits PooledSplineQR at origin=2025 on the exact same refreshed panel and compares both models' direct forecasts and intervals.

The comparison between the two forecast vintages is descriptive, not an accuracy ranking: future observations for 2026-2040 are unavailable. The refreshed run's median across 10 seeds is an ensemble of training seeds, not a fully calibrated posterior distribution.

The Actions artifact retains model checkpoints, country forecast outputs, aggregate source audit and summary reports. It does not contain the HFC archive, individual HFC observations or the merged training panel.


## Model checkpoints and result storage

The ten trained state dictionaries are committed directly to the project repository under `models/neuraltfr-2025/`:

- `models/neuraltfr-2025/forecast_2025_s1234.pt`
- through `models/neuraltfr-2025/forecast_2025_s1243.pt`;
- `models/neuraltfr-2025/checkpoint_sha256.json` records the SHA-256 digest of every checkpoint.

After all ten files are verified, the training workflow copies them from the isolated NeuralTFR checkout into this tracked project directory and commits them to the same PR branch. Merging that PR puts the weights in `main`. A second copy remains in the Actions artifact `neuraltfr-refresh-2025-<commit SHA>` for 90 days. The artifact and repository both contain trained model outputs, not the restricted HFC archive, individual HFC records, or merged training panel.

The original HFC-only training attempts did not persist their weights. The corrected workflow checks the exact set of ten filenames and writes the checksum manifest before copying the checkpoints into the repository.

## Sources and required attribution

- Human Fertility Collection, Max Planck Institute for Demographic Research and Vienna Institute of Demography, https://www.fertilitydata.org (download date recorded in each run's source audit). HFC citation guidance asks users to cite the database, both institutions, the access URL and the download date, and to credit original country-level sources where appropriate.
- Human Fertility Database update history, https://www.humanfertility.org/Data/WhatsNew.
- HFD Short-Term Fertility Fluctuations, https://www.humanfertility.org/Data/STFF/.
- Eurostat, demo_fmonth, https://ec.europa.eu/eurostat/databrowser/view/demo_fmonth/.
- Australian Bureau of Statistics, Births, Australia, 2025 (2024 and 2025 TFR), https://www.abs.gov.au/statistics/people/population/births-australia/2025.
- Statistics Canada, Fertility and baby names, 2025, https://www150.statcan.gc.ca/n1/daily-quotidien/260923/dq260923e-eng.htm.
- INSEE, Demographic balance 2025 (TFR 2024-2025), https://www.insee.fr/fr/statistiques/8719824?sommaire=8721209.
- BPS-Statistics Indonesia, SUPAS 2025, https://www.bps.go.id/en/pressrelease/2026/05/05/2645/supas-2025--the-total-fertility-rate--tfr--is-2-13---the-infant-mortality-rate--imr--is-14-12--and-the-percentage-of-older-persons-has-reached-11-97-percent-.html.
- Italian National Institute of Statistics (Istat), Births and fertility of the resident population, https://www.istat.it/wp-content/uploads/2026/11/Births-and-fertility-of-the-resident-population_Year-2026.pdf.
- Japan Ministry of Health, Labour and Welfare, 2025 final vital statistics (TFR=1.14), https://www.mhlw.go.jp/toukei/saikin/hw/jinkou/kakutei25/dl/04_houdouR07.pdf.
- South Korea Ministry of Data and Statistics, Birth Statistics in 2025 (TFR=0.80), https://mods.go.kr/board.es?act=view&bid=11773&list_no=447264&mid=a20101000000&ref_bid=&tag=.
- Stats NZ, Births and deaths: year ended December 2025, https://www.stats.govt.nz/information-releases/births-and-deaths-year-ended-december-2025-including-abridged-period-life-table/.
- INSEE, monthly births through October 2026, https://www.insee.fr/fr/statistiques/9161379.
- Statistics Poland, demographic situation October 2026, https://ssgk.stat.gov.pl/10.2026/Ludnosc.html.
- Stats NZ, Births and deaths: year ended September 2026, https://www.stats.govt.nz/information-releases/births-and-deaths-year-ended-september-2026/.
- Japan MHLW, September 2026 rapid vital-statistics release, https://www.mhlw.go.jp/toukei/saikin/hw/jinkou/geppo/s2026/dl/202609.pdf.
- Taiwan Registration Department, November 2026 household-registration statistics, https://www.ris.gov.tw/info-liferay/app/channel/newsEnglishDetail/26337287.
