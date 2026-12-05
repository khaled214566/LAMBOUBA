"""
EnergyMind Tunisia — Train the hybrid detector on the v4 dataset
================================================================
Thin entry point: same ``run_training`` as the original pipeline, pointed at
``data/v4/processed`` and writing to its own model bundle and report.

Kept deliberately separate from ``train_hybrid.py`` so a v4 run can never
overwrite ``models/hybrid_xgb_ewma`` or ``reports/ewma_hybrid_results.json``.
The two datasets differ in size, meter count and held-out set, so their numbers
are only comparable side by side — not interchangeable.

    python -m src.models.train_v4
"""

from __future__ import annotations

import argparse
from pathlib import Path

from src.data.config import MODELS_DIR, PROJECT_ROOT
from src.models.train_hybrid import run_training

V4_PROCESSED_DIR = PROJECT_ROOT / "data" / "v4" / "processed"
V4_MODEL_DIR = MODELS_DIR / "hybrid_xgb_ewma_v4"
V4_RESULTS_PATH = PROJECT_ROOT / "reports" / "ewma_hybrid_results_v4.json"


def main() -> None:
    ap = argparse.ArgumentParser(description="Train the hybrid XGBoost + EWMA detector on v4.")
    ap.add_argument("--processed-dir", type=Path, default=V4_PROCESSED_DIR)
    ap.add_argument("--output-dir", type=Path, default=V4_MODEL_DIR)
    ap.add_argument("--results-path", type=Path, default=V4_RESULTS_PATH)
    args = ap.parse_args()

    run_training(
        output_dir=args.output_dir,
        processed_dir=args.processed_dir,
        results_path=args.results_path,
    )


if __name__ == "__main__":
    main()
