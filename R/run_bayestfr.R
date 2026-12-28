#!/usr/bin/env Rscript
# Run the official bayesTFR hierarchical model on an origin-truncated panel.
# Usage: Rscript R/run_bayestfr.R <input_wide_tsv> <origin> <horizon> <output_dir>
# The wide TSV must use bayesTFR's country, country_code, year columns and last.observed.

suppressPackageStartupMessages(library(bayesTFR))
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 4) stop("Expected: input_wide_tsv origin horizon output_dir")
input <- normalizePath(args[[1]], mustWork = TRUE)
origin <- as.integer(args[[2]])
horizon <- as.integer(args[[3]])
out <- args[[4]]
if (origin < 1950 || horizon < 1) stop("Invalid origin or horizon")
if (packageVersion("bayesTFR") < "7.4.5") warning("Tested against bayesTFR 7.4-5; record your installed version")

dir.create(out, recursive = TRUE, showWarnings = FALSE)
sims <- file.path(out, paste0("sim_", origin))
preds <- file.path(out, paste0("predictions_", origin))
dir.create(sims, recursive = TRUE, showWarnings = FALSE)
dir.create(preds, recursive = TRUE, showWarnings = FALSE)

# Full settings are intentionally close to the published NeuralTFR/BayesTFR comparison.
# For a smoke test, lower iter2/iter3 via environment variables and label the run as pilot.
iter2 <- as.integer(Sys.getenv("BAYESTFR_ITER2", "65000"))
iter3 <- as.integer(Sys.getenv("BAYESTFR_ITER3", "55000"))
thin2 <- as.integer(Sys.getenv("BAYESTFR_THIN2", "1"))
thin3 <- as.integer(Sys.getenv("BAYESTFR_THIN3", "10"))
burnin2 <- as.integer(Sys.getenv("BAYESTFR_BURNIN2", "5000"))
burnin3 <- as.integer(Sys.getenv("BAYESTFR_BURNIN3", "5000"))
chains <- as.integer(Sys.getenv("BAYESTFR_CHAINS", "3"))
trajectories <- as.integer(Sys.getenv("BAYESTFR_TRAJECTORIES", "2000"))
seed <- as.integer(Sys.getenv("BAYESTFR_SEED", "1234"))
parallel_chains <- tolower(Sys.getenv("BAYESTFR_PARALLEL", "false")) %in% c("1", "true", "yes")

run.tfr.mcmc(nr.chains = chains, iter = iter2, thin = thin2, output.dir = sims,
             annual = TRUE, uncertainty = FALSE, ar.phase2 = TRUE,
             my.tfr.file = input, use.wpp.data = TRUE, wpp.year = 2024,
             start.year = 1950, present.year = origin,
             seed = seed, parallel = parallel_chains, nr.nodes = chains, verbose = TRUE)
run.tfr3.mcmc(sim.dir = sims, nr.chains = chains, iter = iter3, thin = thin3,
              seed = seed, parallel = parallel_chains, nr.nodes = chains, verbose = TRUE)

diag2 <- tfr.diagnose(sim.dir = sims, thin = thin2, burnin = burnin2, express = FALSE, verbose = TRUE)
diag3 <- tfr3.diagnose(sim.dir = sims, thin = thin3, burnin = burnin3, express = FALSE, verbose = TRUE)
saveRDS(list(phase2 = diag2, phase3 = diag3), file.path(out, sprintf("diagnostics_%d.rds", origin)))
writeLines(c(capture.output(print(summary(diag2))), "", capture.output(print(summary(diag3)))),
           file.path(out, sprintf("diagnostics_%d.txt", origin)))

tfr.predict(sim.dir = sims, end.year = origin + horizon,
            burnin = burnin2, nr.traj = trajectories, use.tfr3 = TRUE,
            burnin3 = burnin3, output.dir = preds, seed = seed, verbose = TRUE)
summary_file <- file.path(preds, "predictions", "projection_summary_user_friendly.csv")
if (!file.exists(summary_file)) stop("BayesTFR did not write the user-friendly projection summary")
file.copy(summary_file, file.path(out, sprintf("summary_%d.csv", origin)), overwrite = TRUE)
writeLines(capture.output(sessionInfo()), file.path(out, sprintf("sessionInfo_%d.txt", origin)))
writeLines(as.character(packageVersion("bayesTFR")), file.path(out, sprintf("bayesTFR_version_%d.txt", origin)))
