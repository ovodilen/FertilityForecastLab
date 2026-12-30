# FertilityFusionNet model artifacts

This directory stores trained FFN weights and their validation reports once a training run has completed successfully.

Expected layout:

- full/: full model with age-profile, population-pyramid, country-context and cohort/Lexis encoders;
- static-only/: matched ablation without the cohort input branch;
- ffn_ablation_comparison.csv: per-horizon comparison against the static-only and last-observed-TFR baselines;
- ffn_statistical_comparison.json: paired country-cluster bootstrap confidence intervals and an unseen-country routing diagnostic;
- SHA-256 manifest: checksums for committed checkpoints and model manifests.

The training code and reproducibility contract are documented in docs/fertility_fusion_net.md.

No checkpoint is considered a validated model until the full model has been evaluated on both the later-period temporal test and the country-held-out test. The cohort encoder is retained only if it improves held-out performance against the static-only ablation and the persistence baseline.

Model binaries are committed here after a successful training run; generated Parquet panel inputs remain in reproducible Actions artifacts and are not committed to Git.
