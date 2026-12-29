# NeuralTFR refresh on recent fertility observations

## Goal and model definition

This experiment preserves the published NeuralTFR implementation and architecture, but trains a fresh set of weights using observed annual TFR data through the 2025 calendar year. The upstream implementation is pinned to commit 376fb7611a368f9e79d739a36612981cc35e77d7 and checked out as an external dependency; its source is not copied into this repository.

The GRU model consumes 12 annual TFR observations and predicts 15 future years, reporting five quantiles (2.5%, 10%, 50%, 90%, 97.5%). The new forecast origin is 2025, so the direct forecast is 2026-2040. The original origin-2023 model remains unchanged as a reference vintage.

## Annual training data

The pinned upstream panel already had annual TFR observations for:
- 2024: 71 raw country/area observations;
- 2025: 10 raw country/area observations;
- no 2026 annual TFR observations.

Two additional national statistical releases provide annual 2025 TFRs not present in the pinned source panel: Japan (1.14, final 2025 vital-statistics figure published 30 September 2026) and South Korea (0.80, final 2025 birth statistics published 26 August 2026). They are stored in data/sources/fertility_national_2025_tfr.csv with publisher, status, date, and source URL.

The upstream panel is a union of the UN Empirical Portal and national/international sources. Its 2024/2025 observations include vital-registration, register, survey and estimate records; the original source labels are retained upstream.

The refresh adds the public Human Fertility Collection (HFC) pooled file for females, all birth orders combined. The extraction retains only:
- calendar-year values (AgeDef=ACY);
- one-year periods (Year1=Year2);
- 2024 or 2025;
- positive TFR values.

It preserves the HFC area code, source collection, source type, reference code, notes, and source filename in a local audit extract. Exact duplicate country-year-TFR values already present in the pinned NeuralTFR panel are not counted twice. HFC note code 10 records remain in the local audit extract but are excluded from the training panel. Other HFC notes, including provisional-data and territory-coverage notes, are preserved and must be considered when interpreting the data.

Only exact ISO3 matches to the WPP2024 mapping are fed to NeuralTFR. Non-matching HFC areas are kept in the source audit rather than silently mapped to a larger territory. The panel is strictly capped at 2025; no projected WPP values, partial 2026 counts, or future observations enter training.

HFC is a heterogeneous supplement to HFD: it may contain official vital statistics, survey-derived estimates and research reconstructions. The HFC itself warns that comparability and reliability can be lower than HFD. Its FAQ permits use and local retention, but requires written permission to republish parts of its data. Consequently:
- the HFC raw archive, derived HFC rows and the merged training panel are downloaded/created only in the temporary training environment;
- neither HFC records nor the merged country-year training panel are committed or uploaded as workflow artifacts;
- the project retains the source URL, date, archive hash, aggregate coverage counts and filtering rules;
- trained model outputs and aggregate reports are retained with HFC attribution.

The HFD's own derived indicators are published under CC BY 4.0, but the original input data on country pages remain under their providers' terms and may not be republished without permission. The refresh therefore obtains recent HFD/HFC series through the HFC runtime download and does not copy source tables into the public repository.

## 2026 data: monitoring only, not annual TFR training targets

data/sources/fertility_2026_partial.csv stores the latest found 2026 observations with their actual period definitions:
- France: provisional monthly live births, January-October 2026 (INSEE);
- Poland: preliminary monthly births, January-September 2026 (Statistics Poland); published values are rounded to 0.1 thousand;
- New Zealand: total fertility rate 1.51 and 56,268 registered births for the 12 months ended June 2026 (Stats NZ), plus the comparable 12 months ended June 2025;
- Taiwan: household-registration live births for September and November 2026, and the July-September quarter (RIS).

These series are not interchangeable. In particular, a rolling 12-month TFR is not a calendar-year TFR, and monthly birth counts do not give age-specific fertility rates or TFR without age-specific female exposure denominators. They are retained for monitoring and later nowcasting, but are not fed to NeuralTFR as year-2026 annual TFR.

The HFD Short-Term Fertility Fluctuations database is a useful monthly source and is CC BY 4.0, but its latest published availability table is dated 2 March 2026 and generally ends in 2025. Eurostat monthly live-birth dataset demo_fmonth was last updated 30 September 2026 and currently has coverage through 2025. Neither provides a full 2026 annual TFR.

## Reproduction

The workflow .github/workflows/neuraltfr-refresh.yml:
1. checks out the pinned NeuralTFR source and its original panel;
2. downloads the HFC TFR/MAB pooled archive into the ephemeral training environment;
3. constructs and audits the 2025-cutoff panel locally;
4. trains 10 independent seeds (1234-1243) from scratch at origin 2025;
5. writes 2026-2040 country forecasts and compares the 2026-2038 paths against the original origin-2023 forecasts.

The comparison between the two forecast vintages is descriptive, not an accuracy ranking: future observations for 2026-2040 are unavailable. The refreshed run's median across 10 seeds is an ensemble of training seeds, not a fully calibrated posterior distribution.

The Actions artifact retains model checkpoints, country forecast outputs, aggregate source audit and summary reports. It does not contain the HFC archive, individual HFC observations or the merged training panel.

## Sources and required attribution

- Human Fertility Collection, Max Planck Institute for Demographic Research and Vienna Institute of Demography, https://www.fertilitydata.org (download date recorded in each run's source audit). HFC citation guidance asks users to cite the database, both institutions, the access URL and the download date, and to credit original country-level sources where appropriate.
- Human Fertility Database update history, https://www.humanfertility.org/Data/WhatsNew.
- HFD Short-Term Fertility Fluctuations, https://www.humanfertility.org/Data/STFF/.
- Eurostat, demo_fmonth, https://ec.europa.eu/eurostat/databrowser/view/demo_fmonth/.
- Japan Ministry of Health, Labour and Welfare, 2025 final vital statistics (TFR=1.14), https://www.mhlw.go.jp/toukei/saikin/hw/jinkou/kakutei25/dl/04_houdouR07.pdf.
- South Korea Ministry of Data and Statistics, Birth Statistics in 2025 (TFR=0.80), https://mods.go.kr/board.es?act=view&bid=11773&list_no=447264&mid=a20101000000&ref_bid=&tag=.
- INSEE, monthly births through October 2026, https://www.insee.fr/fr/statistiques/9161379.
- Statistics Poland, demographic situation October 2026, https://ssgk.stat.gov.pl/10.2026/Ludnosc.html.
- Stats NZ, Births and deaths: year ended June 2026, https://www.stats.govt.nz/information-releases/births-and-deaths-year-ended-june-2026/.
- Japan MHLW, September 2026 rapid vital-statistics release, https://www.mhlw.go.jp/toukei/saikin/hw/jinkou/geppo/s2026/dl/202609.pdf.
- Taiwan Registration Department, November 2026 household-registration statistics, https://www.ris.gov.tw/info-liferay/app/channel/newsEnglishDetail/26337287.
