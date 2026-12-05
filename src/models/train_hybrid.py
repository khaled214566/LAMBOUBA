"""
EnergyMind Tunisia — Hybrid XGBoost + Causal CUSUM Training & Evaluation CLI
============================================================================
Loads each spatio-temporal Parquet split once, trains HybridXGBoostDetector,
evaluates val, test_temporal, and test_spatial, and persists model + report.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict

from src.data.config import MODELS_DIR
from src.data.loader import NeighborhoodDataLoader
from src.models.evaluate import evaluate_split
from src.models.xgboost_hybrid import HybridXGBoostDetector

logger = logging.getLogger(__name__)


def run_training(output_dir: Path = MODELS_DIR / "hybrid_xgb_cusum") -> Dict[str, Any]:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    loader = NeighborhoodDataLoader()

    logger.info("Loading spatio-temporal Parquet splits (single-pass read per split)...")
    df_train = loader.load_processed_split("train")
    df_val = loader.load_processed_split("val")
    df_test_t = loader.load_processed_split("test_temporal")
    df_test_s = loader.load_processed_split("test_spatial")

    logger.info("Training HybridXGBoostDetector (CausalCUSUM + 25-class XGBoost)...")
    detector = HybridXGBoostDetector(
        cusum_k=0.75,
        cusum_h=8.0,
        cusum_gamma=0.90,
        cusum_s_max=50.0,
        weight_alpha=0.5,
        n_estimators=300,
        max_depth=6,
        learning_rate=0.08,
    )
    detector.fit(df_train, df_val=df_val, early_stopping_rounds=30, tune_cusum_h=True)
    logger.info(
        f"Tuned standalone CUSUM threshold h={detector.cusum.h} | "
        f"Val temperature T={detector.temperature_:.4f}"
    )

    report: Dict[str, Any] = {
        "cusum_params": {
            "channels": detector.cusum.channels,
            "k": detector.cusum.k,
            "h": detector.cusum.h,
            "gamma": detector.cusum.gamma,
            "s_max": detector.cusum.s_max,
        },
        "temperature": round(detector.temperature_, 4),
        "splits": {},
    }

    for name, df_sp in [("val", df_val), ("test_temporal", df_test_t), ("test_spatial", df_test_s)]:
        logger.info(f"Evaluating on {name} ({len(df_sp):,} rows)...")
        preds = detector.predict(df_sp)
        metrics = evaluate_split(df_sp, preds, name)
        report["splits"][name] = metrics
        logger.info(
            f"  [{name}] Tier-1 Macro-F1={metrics['tier1_macro_f1']} | "
            f"Tier-2 Macro-F1={metrics['tier2_macro_f1_present']} | "
            f"NORMAL FAR={metrics['normal_false_alarm_rate']}"
        )

    out_path = detector.save(output_dir)
    report_path = out_path / "eval_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    logger.info(f"Saved model bundle and evaluation report to {out_path}")

    return report


if __name__ == "__main__":
    run_training()
