"""
EnergyMind Tunisia — Hybrid XGBoost + Causal EWMA Training & Unified Evaluation CLI
===================================================================================
Loads each spatio-temporal Parquet split once, trains HybridXGBoostDetector
(CausalEWMAMonitor + 25-class XGBoost), evaluates val, test_temporal, and test_spatial,
and writes all classification, episode-level monitoring, ECE, and timing results
into one unified file: reports/ewma_hybrid_results.json.
"""

import json
import logging
import time
from pathlib import Path
from typing import Any, Dict

from src.data.config import MODELS_DIR, PROJECT_ROOT
from src.data.loader import NeighborhoodDataLoader
from src.models.evaluate import evaluate_split
from src.models.generate_charts import compute_per_class_df
from src.models.train_hybrid_kalman_ewma import compute_ece, evaluate_monitoring_episodes
from src.models.xgboost_hybrid import HybridXGBoostDetector

logger = logging.getLogger(__name__)

UNIFIED_RESULTS_PATH = PROJECT_ROOT / "reports" / "ewma_hybrid_results.json"


def run_training(
    output_dir: Path = MODELS_DIR / "hybrid_xgb_ewma",
    processed_dir: Path = None,
    results_path: Path = UNIFIED_RESULTS_PATH,
) -> Dict[str, Any]:
    """
    Trains and evaluates the hybrid detector.

    ``processed_dir`` selects which partitioned dataset to train on; the default
    keeps the original ``data/realistic/processed`` behaviour, so existing
    callers and the committed reports are unaffected. ``results_path`` keeps a
    run on a different dataset from overwriting the original unified report.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    loader = NeighborhoodDataLoader(processed_dir=processed_dir)

    logger.info("Loading spatio-temporal Parquet splits...")
    df_train = loader.load_processed_split("train")
    df_val = loader.load_processed_split("val")
    df_test_t = loader.load_processed_split("test_temporal")
    df_test_s = loader.load_processed_split("test_spatial")

    logger.info("Training HybridXGBoostDetector (CausalEWMAMonitor + 25-class XGBoost)...")
    detector = HybridXGBoostDetector(
        weight_alpha=0.5,
        n_estimators=300,
        max_depth=6,
        learning_rate=0.08,
    )
    detector.fit(df_train, df_val=df_val, early_stopping_rounds=30, tune_ewma=True)
    logger.info(
        f"Tuned CausalEWMAMonitor lam={detector.ewma.lam}, h={detector.ewma.h:.4f} | "
        f"Val temperature T={detector.temperature_:.4f}"
    )

    report: Dict[str, Any] = {
        "ewma_params": {
            "channels": detector.ewma.channels,
            "alert_channels": detector.ewma.alert_channels,
            "lam": detector.ewma.lam,
            "h": round(detector.ewma.h, 4),
            "z_clip": detector.ewma.z_clip,
        },
        "temperature": round(detector.temperature_, 4),
        "feature_count": len(detector.feature_cols_),
        "splits": {},
    }

    for name, df_sp in [("val", df_val), ("test_temporal", df_test_t), ("test_spatial", df_test_s)]:
        logger.info(f"Evaluating on {name} ({len(df_sp):,} rows)...")
        t0 = time.perf_counter()
        preds = detector.predict(df_sp)
        elapsed_s = round(time.perf_counter() - t0, 3)

        metrics = evaluate_split(df_sp, preds, name)
        metrics["ece_tier1"] = compute_ece(
            df_sp["label_tier1"].to_numpy(),
            preds["pred_label_tier1"].to_numpy(),
            preds["tier1_confidence"].to_numpy(),
        )
        metrics["monitoring_episodes"] = evaluate_monitoring_episodes(
            df_sp, preds["ewma_any_alert"].to_numpy()
        )
        metrics["per_class_25"] = compute_per_class_df(df_sp, preds, name).to_dict(orient="records")
        metrics["total_inference_s"] = elapsed_s
        report["splits"][name] = metrics

        logger.info(
            f"  [{name}] Tier-1 Macro-F1={metrics['tier1_macro_f1']} | "
            f"Tier-2 Macro-F1={metrics['tier2_macro_f1_present']} | "
            f"NORMAL FAR={metrics['normal_false_alarm_rate']} | "
            f"ECE={metrics['ece_tier1']}"
        )

    out_path = detector.save(output_dir)
    results_path.parent.mkdir(parents=True, exist_ok=True)
    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    with open(out_path / "eval_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    logger.info(f"Saved model bundle to {out_path} and unified results to {results_path}")
    return report


if __name__ == "__main__":
    run_training()
