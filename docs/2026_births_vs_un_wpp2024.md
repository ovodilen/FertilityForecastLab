# 2026 live births versus the UN WPP2024 medium projection

**Snapshot date:** 2027-01-01  
**UN comparison vintage:** World Population Prospects 2024, Medium variant  
**Status:** preliminary monitoring snapshot; 2026 calendar-year actuals are not complete.

## Executive result

A worldwide actual-minus-UN error for calendar year 2026 **cannot yet be calculated** as of 1 January 2027. National registration systems have not published complete, harmonized calendar-year birth totals for most countries. Available reports are partial-year provisional counts, monthly registration counts or rolling 12-month totals.

The UN WPP2024 medium-variant baseline is approximately **132.50 million births worldwide** in 2026. The baseline is a projection, not an observed count. The project must not claim that worldwide births were above or below this level until official actual data cover enough of the world and are reconciled to the WPP geography and definition.

The current data snapshot contains five national/territorial monitoring rows plus the worldwide WPP reference. Its source file is `data/sources/births_2026_partial_vs_wpp2024.csv`.

## Comparable partial-year nowcasts

Where an exact 2026 year-to-date count, the exact same 2025 period and the 2025 full-year actual count are available, the snapshot computes a transparent seasonal-share nowcast:

`2026 annualized estimate = 2026 YTD births / 2025 same-period births * 2025 full-year births`

This assumes that the fraction of annual births occurring in the observed period is the same as in 2025. It is a simple reference nowcast, not a demographic forecast and not a final observed annual count.

| Country | 2026 observed period | 2026 observed | Same period 2025 | 2025 full year | Simple 2026 annualized estimate | UN WPP2024 2026 medium | Estimate minus UN |
|---|---:|---:|---:|---:|---:|---:|---:|
| France | Jan–Oct | 532,923 | 539,041 | 643,905 | **636,597** | 633,972 | **+0.4%** |
| Japan | Jan–Sep | 523,304 | 525,064 | 705,809 | **703,444** | 745,943 | **−5.7%** |
| South Korea | Jan–Aug | 193,783 | 169,211 | 254,341 | **291,275** | 249,556 | **+16.7%** |

These estimates must be interpreted cautiously:

- They extrapolate from only 8–10 months using the 2025 seasonal profile.
- They do not adjust for registration delays, revisions, changes in territorial coverage, migration or differences between national registration definitions and the UN resident-population concept.
- South Korea's strong year-on-year increase is particularly sensitive to continuation of its 2026 monthly growth; the simple method assumes the observed Jan–Aug ratio persists through the remaining months.
- Japan's provisional rapid vital-statistics series and WPP resident-population series may not have identical coverage.
- The three-country sum is not a global estimate and is not representative of the world.

For these three countries only, the simple annualized total is about 1.631 million versus 1.629 million under WPP2024, or approximately +0.1%. This near-zero sum is a coincidence of offsetting country differences; it is not evidence that the UN global projection is accurate.

## Additional partial observations

- **Poland:** approximately 176,000 live births in January–September 2026, around 6,000 fewer than in the same period of 2025. The published value is rounded and should not be used for precise annualization. WPP2024 medium projection: 283,495 births for the full 2026 year.
- **Taiwan:** 7,923 registered births in November 2026, down 0.29% year on year. This is a one-month observation, not a calendar-year total. WPP2024 medium projection: 122,589 births for 2026.
- **New Zealand:** 56,325 registered births in the 12 months ended September 2026, compared with 57,393 in the 12 months ended September 2025. This is a rolling 12-month reference period and must not be relabelled as January–December 2026.

## UN WPP2024 benchmark values

The current snapshot records WPP2024 medium-variant annual birth projections for the world and selected areas:

| Geography | 2026 projected births |
|---|---:|
| World | 132,503,469 |
| India | 22,988,461 |
| China | 8,625,232 |
| Russian Federation | 1,213,374 |
| Japan | 745,943 |
| France | 633,972 |
| Poland | 283,495 |
| Republic of Korea | 249,556 |
| China, Taiwan Province of China | 122,589 |

The country/area projections above are transcribed from the WPP2024 medium-variant comparison table at Population Atlas, which identifies UN WPP2024 as its underlying source. The worldwide total is also shown by PopulationPyramid.net as a WPP2024 medium-variant value. The official UN Data Portal identifies the WPP2024 source and provides the programmatic/data-download route.

**Required next data-engineering step:** ingest the WPP2024 raw annual births indicator directly from the official UN CSV/API and verify every transcribed value (including the world aggregate and territorial treatment) against the source file. Do not silently replace this provisional snapshot without recording the source file hash and retrieval date.

## Interpretation rules

1. A partial-period observed count is never compared numerically with a full-year projected count without explicitly annualizing or selecting a matching projection period.
2. A rolling 12-month number is not a calendar-year number.
3. Provisional registration statistics are marked provisional; estimates are not upgraded to final observations.
4. Countries with no 2026 actual observations remain missing, not zero.
5. The global deviation is **not available** until global coverage and harmonization are sufficient. Do not sum selected countries and call it a world estimate.
6. Retain the UN WPP2024 medium variant as a frozen benchmark vintage even when later UN revisions appear; compare newer revisions in separate columns.

## Reproduction

Install the project and run:

```bash
python scripts/summarize_2026_births_vs_un.py \
  --input data/sources/births_2026_partial_vs_wpp2024.csv \
  --output reports/births-2026-vs-un-wpp2024/initial_snapshot.csv
```

The script computes same-period year-on-year changes and annualized estimates only when an exact prior-year same-period denominator and prior-year full-year total are present. It never extrapolates monthly or rolling-12-month observations.

## Source register

- UN DESA Population Division, [World Population Prospects 2024](https://population.un.org/wpp/) — official source and download portal.
- UN Data Portal, [Total births by sex](https://population.un.org/dataportal/data/indicators/57/locations/900/start/2018/end/2025/table/pivotbylocation) — identifies the official WPP2024 source.
- WPP2024 2026 country/area medium projections: [Population Atlas, 2026 births ranking](https://chinacensus.org/en/world/rankings/births/?year=2026) — secondary presentation of WPP2024 medium values; verify against raw UN files before production use.
- World 2026 WPP2024 medium reference: [PopulationPyramid.net](https://www.populationpyramid.net/fertility/world/) — secondary presentation of the WPP2024 total.
- France, INSEE, [October 2026 births](https://www.insee.fr/fr/statistiques/9161379) — published 26 November 2026; January–October cumulative 532,923 versus 539,041 in 2025; full-year 2025 643,905.
- Japan, Ministry of Health, Labour and Welfare, [September 2026 rapid vital statistics](https://www.mhlw.go.jp/toukei/saikin/hw/jinkou/geppo/s2026/dl/202609.pdf) — January–September 2026 cumulative 523,304 versus 525,064 in 2025; 2025 provisional annual series 705,809.
- Republic of Korea, Ministry of Data and Statistics, [August 2026 vital statistics](https://www.mods.go.kr/boardDownload.es?bid=204&list_no=447664&seq=4) — January–August 2026 cumulative 193,783 versus 169,211 in 2025; 2025 annual count 254,341.
- Poland, Statistics Poland, [Demographic situation, January–September 2026](https://ssgk.stat.gov.pl/10.2026/Ludnosc.html) — approximately 176,000 births, around 6,000 fewer year on year.
- Taiwan, Ministry of the Interior, [November 2026 household-registration statistics](https://www.ris.gov.tw/info-liferay/app/channel/newsEnglishDetail/26337287) — 7,923 births in November 2026, down 0.29% year on year.
- New Zealand, Stats NZ, [Year ended September 2026](https://www.stats.govt.nz/information-releases/births-and-deaths-year-ended-september-2026/) — 56,325 registered births in the trailing 12 months, versus 57,393 in the previous corresponding 12 months.

## Roadmap link

This monitor implements the first data deliverable for **R0-05** in `/ROADMAP.md`. It does not close R0-05: direct UN raw-file ingestion, broader national coverage, registration-definition harmonization and final calendar-year observations remain outstanding.
