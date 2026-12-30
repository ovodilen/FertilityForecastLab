#!/usr/bin/env python3
"""Train FertilityFusionNet and its matched static-only ablation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from fertility_lab.ffn_training import train_fertility_fusion_net


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel-dir", type=Path, default=Path("data/training"))
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("models/fertility-fusion-net/full"),
    )
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--train-target-end-year", type=int, default=2000)
    parser.add_argument("--validation-target-end-year", type=int, default=2005)
    parser.add_argument("--validation-origin-start-year", type=int, default=2000)
    parser.add_argument("--test-origin-start-year", type=int, default=2005)
    parser.add_argument("--heldout-country-fraction", type=float, default=0.20)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--learning-rate", type=float, default=1e-3)
    parser.add_argument("--weight-decay", type=float, default=1e-4)
    parser.add_argument("--patience", type=int, default=6)
    parser.add_argument("--dropout", type=float, default=0.15)
    parser.add_argument(
        "--static-only",
        action="store_true",
        help="Disable the cohort GRU/attention branch for a matched ablation run.",
    )
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    manifest = train_fertility_fusion_net(
        panel_path=args.panel_dir / "ffn_training_panel.parquet",
        cohort_path=args.panel_dir / "ffn_cohort_sequences.parquet",
        panel_manifest_path=args.panel_dir / "ffn_training_manifest.json",
        output_dir=args.output_dir,
        seed=args.seed,
        train_target_end_year=args.train_target_end_year,
        validation_target_end_year=args.validation_target_end_year,
        validation_origin_start_year=args.validation_origin_start_year,
        test_origin_start_year=args.test_origin_start_year,
        heldout_country_fraction=args.heldout_country_fraction,
        epochs=args.epochs,
        batch_size=args.batch_size,
        learning_rate=args.learning_rate,
        weight_decay=args.weight_decay,
        patience=args.patience,
        dropout=args.dropout,
        use_cohort=not args.static_only,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
