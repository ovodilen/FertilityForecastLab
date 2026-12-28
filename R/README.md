# BayesTFR adapter

The R runner uses the CRAN `bayesTFR` package, not a reimplementation of the Bayesian hierarchical model. The current CRAN package version at project assembly was 7.4-5. Record `packageVersion("bayesTFR")` and `sessionInfo()` for each run.

Create a BayesTFR wide input file from the same annual-median empirical TFR panel used for NeuralTFR scoring. Its columns are `country`, `country_code`, one column per year (e.g. 1950, 1951, ... origin), and country-specific `last.observed`. Interior missing years are linearly interpolated; leading and trailing blanks are preserved. See the format of `bayestfr/input/empirical_2006.txt` in the pinned NeuralTFR repository. Then run:

```bash
Rscript R/run_bayestfr.R path/to/empirical_2006.txt 2006 15 results/bayestfr
```

Full MCMC defaults are intentionally computationally expensive. For a smoke test only, set `BAYESTFR_ITER2`, `BAYESTFR_ITER3` and corresponding burn-in environment variables to lower values; never merge pilot runs with full final results.

## Install the WPP2024 data package

`bayesTFR` uses its WPP location/inclusion tables when `wpp.year = 2024`. The WPP2024 R data package is distributed from GitHub rather than CRAN because of its size:

```r
install.packages("remotes")
remotes::install_github("PPgp/wpp2024")
install.packages("bayesTFR")
```

The runner defaults to sequential chains. Set `BAYESTFR_PARALLEL=true` only after installing the optional `snowFT` package.
