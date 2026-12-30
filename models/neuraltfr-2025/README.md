# NeuralTFR origin-2025 checkpoints

This directory stores the ten independently trained NeuralTFR state dictionaries for forecast origin 2025 (direct forecasts for 2026–2040), using seeds 1234–1243.

Files:
- `forecast_2025_s1234.pt` through `forecast_2025_s1243.pt`
- `checkpoint_sha256.json`: SHA-256 digest for every checkpoint.

The training workflow copies the checkpoints here only after verifying that all ten expected files exist. The workflow commits them to its PR branch; once that PR is merged, the weights are part of `main`.

Training inputs subject to Human Fertility Collection redistribution restrictions (the raw HFC archive, extracted HFC records, and merged training panel) are deliberately not stored here.
