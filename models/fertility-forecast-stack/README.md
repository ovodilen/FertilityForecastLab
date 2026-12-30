# FertilityForecastStack model artifacts

This directory stores a reference coefficient manifest for FertilityForecastStack at forecast origin 2023.

- \`weights_origin_2023.json\` contains global and horizon-banded non-negative weights fitted from historical forecasts with observed target years strictly before 2023.
- The coefficients combine NeuralTFR, PooledSplineQR and ABM v0.2.
- The current WPP2024 workflow re-estimates the coefficients on each run and publishes the exact fresh manifest as \`ensemble_weights.json\` in its Actions artifact. The checked-in JSON is a reproducible reference snapshot, not a substitute for the run-specific manifest.
- Each forecast row records the available components, so one- or two-model fallback forecasts can be distinguished from the full three-model stack.

The stack is a research candidate. Its validation does not yet establish statistical superiority over NeuralTFR on every horizon or cohort. See [the full specification](../../docs/fertility_forecast_stack.md).
