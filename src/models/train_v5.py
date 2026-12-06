"""
EnergyMind Tunisia — Train the hybrid detector on the v5 dataset
================================================================
Same recipe as v4 (``train_hybrid.run_training``), pointed at ``data/v5/processed``
and writing to its own bundle and report, so v4 results are never overwritten.

    python -m src.models.train_v5
"""

from __future__ import annotations

import argparse
from pathlib import Path

from src.data.config import MODELS_DIR, PROJECT_ROOT
from src.models.train_hybrid import run_training

V5_PROCESSED_DIR = PROJECT_ROOT / "data" / "v5" / "processed"
V5_MODEL_DIR = MODELS_DIR / "hybrid_xgb_ewma_v5"
V5_RESULTS_PATH = PROJECT_ROOT / "reports" / "ewma_hybrid_results_v5.json"


def main() -> None:
    ap = argparse.ArgumentParser(description="Train the hybrid XGBoost + EWMA detector on v5.")
    ap.add_argument("--processed-dir", type=Path, default=V5_PROCESSED_DIR)
    ap.add_argument("--output-dir", type=Path, default=V5_MODEL_DIR)
    ap.add_argument("--results-path", type=Path, default=V5_RESULTS_PATH)
    args = ap.parse_args()
    run_training(output_dir=args.output_dir, processed_dir=args.processed_dir, results_path=args.results_path)


if __name__ == "__main__":
    main()
