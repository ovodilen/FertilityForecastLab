#!/usr/bin/env Rscript
# Run or resume one BayesTFR MCMC chunk, then finalize the saved posterior.
# The same chain state is passed between GitHub Actions jobs as an artifact.

suppressPackageStartupMessages(library(bayesTFR))
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 4) {
  stop("Expected: stage origin chunk_iterations input_wide_tsv (use '-' when unused)")
}

stage <- args[[1]]
origin <- as.integer(args[[2]])
chunk.iter <- as.integer(args[[3]])
input.arg <- args[[4]]
out <- file.path("results", "longrun", "bayestfr")
sims <- file.path(out, paste0("sim_", origin))
preds <- file.path(out, paste0("predictions_", origin))

iter2 <- as.integer(Sys.getenv("BAYESTFR_ITER2", "65000"))
iter3 <- as.integer(Sys.getenv("BAYESTFR_ITER3", "55000"))
thin2 <- as.integer(Sys.getenv("BAYESTFR_THIN2", "1"))
thin3 <- as.integer(Sys.getenv("BAYESTFR_THIN3", "10"))
burnin2 <- as.integer(Sys.getenv("BAYESTFR_BURNIN2", "5000"))
burnin3 <- as.integer(Sys.getenv("BAYESTFR_BURNIN3", "5000"))
chains <- as.integer(Sys.getenv("BAYESTFR_CHAINS", "3"))
trajectories <- as.integer(Sys.getenv("BAYESTFR_TRAJECTORIES", "2000"))
seed <- as.integer(Sys.getenv("BAYESTFR_SEED", "1234"))
buffer.size <- as.integer(Sys.getenv("BAYESTFR_BUFFER_SIZE", "100"))
parallel.chains <- tolower(Sys.getenv("BAYESTFR_PARALLEL", "true")) %in% c("1", "true", "yes")

if (is.na(origin) || origin < 1950) stop("Invalid forecast origin")
if (is.na(buffer.size) || buffer.size < 1) stop("Buffer size must be positive")
if (stage == "finalize") {
  if (chunk.iter != 0) stop("Finalization uses chunk_iterations=0")
} else {
  if (is.na(chunk.iter) || chunk.iter < 1 || chunk.iter %% buffer.size != 0) {
    stop("Chunk iterations must be a positive multiple of buffer.size")
  }
}
if (packageVersion("bayesTFR") != "7.4.5") {
  stop("Expected bayesTFR 7.4-5, found ", as.character(packageVersion("bayesTFR")))
}

iteration.counts <- function(mcmc.set) {
  vapply(mcmc.set$mcmc.list, function(chain) as.integer(chain$finished.iter), integer(1))
}

assert.iterations <- function(mcmc.set, expected, label) {
  counts <- iteration.counts(mcmc.set)
  if (length(counts) != chains || any(counts != expected)) {
    stop(label, " iteration mismatch: ", paste(names(counts), counts, sep = "=", collapse = ", "),
         "; expected ", expected, " in each of ", chains, " chains")
  }
  counts
}

write.progress <- function(phase, counts) {
  writeLines(
    c(paste0("phase=", phase),
      paste0("chain_", names(counts), "_finished_iterations=", as.integer(counts))),
    file.path(sims, paste0(phase, "_progress.txt"))
  )
}

if (stage == "phase2-start") {
  if (file.exists(sims) && length(list.files(sims, all.files = TRUE, no.. = TRUE)) > 0) {
    stop("Phase II output directory is not empty; refusing to overwrite chain state")
  }
  input <- normalizePath(input.arg, mustWork = TRUE)
  dir.create(sims, recursive = TRUE, showWarnings = FALSE)
  result <- run.tfr.mcmc(
    nr.chains = chains, iter = chunk.iter, thin = thin2, output.dir = sims,
    annual = TRUE, uncertainty = FALSE, ar.phase2 = TRUE,
    my.tfr.file = input, use.wpp.data = TRUE, wpp.year = 2024,
    start.year = 1950, present.year = origin, seed = seed,
    parallel = parallel.chains, nr.nodes = chains, buffer.size = buffer.size,
    verbose = TRUE, verbose.iter = 1000
  )
  counts <- assert.iterations(result, chunk.iter, "Phase II start")
  write.progress("phase2", counts)
} else if (stage == "phase2-continue") {
  if (!has.tfr.mcmc(sims)) stop("Phase II checkpoint is missing")
  before <- iteration.counts(get.tfr.mcmc(sims))
  if (length(before) != chains || length(unique(before)) != 1) {
    stop("Phase II chains have inconsistent checkpoint positions")
  }
  continue.tfr.mcmc(
    iter = chunk.iter, output.dir = sims,
    parallel = parallel.chains, nr.nodes = chains,
    verbose = TRUE, verbose.iter = 1000
  )
  after <- assert.iterations(get.tfr.mcmc(sims), before[[1]] + chunk.iter, "Phase II continuation")
  write.progress("phase2", after)
} else if (stage == "phase3-start") {
  if (!has.tfr.mcmc(sims)) stop("Phase II checkpoint is missing")
  if (has.tfr3.mcmc(sims)) stop("Phase III checkpoint already exists; refusing to overwrite it")
  result <- run.tfr3.mcmc(
    sim.dir = sims, nr.chains = chains, iter = chunk.iter, thin = thin3,
    seed = seed, parallel = parallel.chains, nr.nodes = chains,
    buffer.size = buffer.size, verbose = TRUE, verbose.iter = 1000
  )
  counts <- assert.iterations(result, chunk.iter, "Phase III start")
  write.progress("phase3", counts)
} else if (stage == "phase3-continue") {
  if (!has.tfr3.mcmc(sims)) stop("Phase III checkpoint is missing")
  before <- iteration.counts(get.tfr3.mcmc(sims))
  if (length(before) != chains || length(unique(before)) != 1) {
    stop("Phase III chains have inconsistent checkpoint positions")
  }
  continue.tfr3.mcmc(
    sim.dir = sims, iter = chunk.iter,
    parallel = parallel.chains, nr.nodes = chains,
    verbose = TRUE, verbose.iter = 1000
  )
  after <- assert.iterations(get.tfr3.mcmc(sims), before[[1]] + chunk.iter, "Phase III continuation")
  write.progress("phase3", after)
} else if (stage == "finalize") {
  if (!has.tfr.mcmc(sims) || !has.tfr3.mcmc(sims)) {
    stop("Both BayesTFR MCMC phases must exist before finalization")
  }
  phase2 <- get.tfr.mcmc(sims)
  phase3 <- get.tfr3.mcmc(sims)
  phase2.counts <- assert.iterations(phase2, iter2, "Phase II final")
  phase3.counts <- assert.iterations(phase3, iter3, "Phase III final")

  diag2 <- tfr.diagnose(sim.dir = sims, thin = thin2, burnin = burnin2,
                        express = FALSE, verbose = TRUE)
  diag3 <- tfr3.diagnose(sim.dir = sims, thin = thin3, burnin = burnin3,
                         express = FALSE, verbose = TRUE)
  saveRDS(list(phase2 = diag2, phase3 = diag3),
          file.path(out, sprintf("diagnostics_%d.rds", origin)))
  writeLines(c(capture.output(print(summary(diag2))), "",
               capture.output(print(summary(diag3)))),
             file.path(out, sprintf("diagnostics_%d.txt", origin)))

  dir.create(preds, recursive = TRUE, showWarnings = FALSE)
  tfr.predict(
    sim.dir = sims, end.year = origin + 77,
    burnin = burnin2, nr.traj = trajectories, use.tfr3 = TRUE,
    burnin3 = burnin3, output.dir = preds, seed = seed, verbose = TRUE
  )
  summary.file <- file.path(preds, "predictions", "projection_summary_user_friendly.csv")
  if (!file.exists(summary.file)) stop("BayesTFR did not write the user-friendly projection summary")
  file.copy(summary.file, file.path(out, sprintf("summary_%d.csv", origin)), overwrite = TRUE)
  writeLines(capture.output(sessionInfo()), file.path(out, sprintf("sessionInfo_%d.txt", origin)))
  writeLines(as.character(packageVersion("bayesTFR")),
             file.path(out, sprintf("bayesTFR_version_%d.txt", origin)))
  writeLines(
    c("bayesTFR=7.4.5", paste0("origin=", origin),
      paste0("chains=", chains), paste0("phase2_iterations_per_chain=", iter2),
      paste0("phase3_iterations_per_chain=", iter3),
      paste0("phase2_chain_iterations=", paste(phase2.counts, collapse = ",")),
      paste0("phase3_chain_iterations=", paste(phase3.counts, collapse = ",")),
      paste0("seed=", seed), paste0("phase2_thin=", thin2),
      paste0("phase3_thin=", thin3), paste0("phase2_burnin=", burnin2),
      paste0("phase3_burnin=", burnin3), paste0("posterior_trajectories=", trajectories)),
    file.path(out, "mcmc_run_settings.txt")
  )
} else {
  stop("Unknown BayesTFR stage: ", stage)
}

cat("Completed stage ", stage, " for origin ", origin, "\n", sep = "")
