"""
EnergyMind Tunisia — Episode-Level Comparison of the Three Hybrid Monitors
=========================================================================
Scores the saved detectors (A: CUSUM, B: EWMA, C: Kalman+EWMA) at both row
level and episode level on every evaluation split, and writes a single
comparison artifact.

This is an evaluation harness: it loads already-trained bundles and does not
retrain or modify them. Run the training entry points first if a bundle is
missing::

    python -m src.models.train_hybrid              # experiment A
    python -m src.models.train_hybrid_kalman_ewma  # experiments A, B, C

Then::

    python -m src.models.evaluate_episodes
    python -m src.models.evaluate_episodes --k 3 --n 10   # stricter rule

Output: ``reports/episode_level_comparison.json``
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd

from src.data.config import MODELS_DIR, PROJECT_ROOT
from src.data.loader import NeighborhoodDataLoader
from src.models.episode_eval import evaluate_episodes
from src.models.evaluate import evaluate_split
from src.models.train_hybrid_kalman_ewma import ExperimentalHybridDetector
from src.models.xgboost_hybrid import HybridXGBoostDetector

logger = logging.getLogger(__name__)

SPLITS: Tuple[str, ...] = ("val", "test_temporal", "test_spatial")

# (experiment key, human label, model directory, loader)
EXPERIMENTS: Tuple[Tuple[str, str, str, str], ...] = (
    ("A_cusum", "XGBoost + CUSUM", "hybrid_xgb_cusum", "hybrid"),
    ("B_ewma", "XGBoost + EWMA", "hybrid_xgb_ewma", "experimental"),
    ("C_kalman_ewma", "XGBoost + Kalman-EWMA", "hybrid_xgb_kalman_ewma", "experimental"),
)

REPORT_PATH = PROJECT_ROOT / "reports" / "episode_level_comparison.json"


def _load_detector(kind: str, model_dir: Path):
    """Loads a detector bundle, returning (detector, predict_fn) or None."""
    if not (model_dir / "detector_state.joblib").exists():
        logger.warning(
            "Skipping %s: detector_state.joblib not found (train it first)", model_dir.name
        )
        return None

    if kind == "hybrid":
        det = HybridXGBoostDetector.load(model_dir)
        return det, det.predict

    det = ExperimentalHybridDetector.load(model_dir)
    return det, lambda df: det.predict_with_timing(df)[0]


def run_comparison(
    k: int,
    n: int,
    processed_dir: Optional[Path] = None,
    experiments: Tuple[Tuple[str, str, str, str], ...] = EXPERIMENTS,
) -> Dict[str, Any]:
    """
    ``processed_dir`` chooses which partitioned dataset to score on (default:
    the original ``data/realistic/processed``), and ``experiments`` which model
    bundles to load, so the same harness serves both the original run and a
    retrained one without either overwriting the other's report.
    """
    loader = NeighborhoodDataLoader(processed_dir=processed_dir)
    logger.info("Loading evaluation splits...")
    frames: Dict[str, pd.DataFrame] = {s: loader.load_processed_split(s) for s in SPLITS}

    out: Dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "confirmation_rule": {"k": k, "n": n},
        "note": (
            "Episode = maximal run of consecutive rows sharing one meter_id and one "
            "ground-truth label_25. An episode counts as detected when k correct "
            "predictions fall within any trailing window of n rows."
        ),
        "experiments": {},
        "dataset": str(
            (processed_dir or "data/realistic/processed")
        ).replace("\\", "/"),
    }

    for key, label, dirname, kind in experiments:
        loaded = _load_detector(kind, MODELS_DIR / dirname)
        if loaded is None:
            continue
        _det, predict = loaded
        logger.info("=== %s (%s) ===", label, dirname)

        exp: Dict[str, Any] = {"label": label, "model_dir": dirname, "splits": {}}
        for split in SPLITS:
            df = frames[split]
            preds = predict(df)
            exp["splits"][split] = {
                "row_level": evaluate_split(df, preds, split),
                "episode_level": evaluate_episodes(df, preds, split, k=k, n=n),
            }
            ep = exp["splits"][split]["episode_level"]
            logger.info(
                "  %-14s macro row recall %.4f -> macro episode recall %.4f "
                "(%d episodes, %.2f false alerts/meter-day)",
                split,
                ep["macro_row_recall"],
                ep["macro_episode_recall"],
                ep["anomaly_episodes_total"],
                ep["false_alerts_per_meter_day"],
            )
        out["experiments"][key] = exp

    return out


def _print_tables(report: Dict[str, Any]) -> None:
    exps = report["experiments"]
    if not exps:
        print("No detector bundles found — nothing to compare.")
        return

    k = report["confirmation_rule"]["k"]
    n = report["confirmation_rule"]["n"]

    print("\n" + "=" * 92)
    print(f"EPISODE-LEVEL vs ROW-LEVEL  (confirmation rule: {k} of {n})")
    print("=" * 92)

    for key, exp in exps.items():
        print(f"\n{exp['label']}  [{key}]")
        header = (
            f"  {'split':<14}{'row acc':>9}{'macro row':>11}{'macro ep':>10}"
            f"{'episodes':>10}{'FA/meter-day':>14}"
        )
        print(header)
        print("  " + "-" * (len(header) - 2))
        for split, m in exp["splits"].items():
            rl, ep = m["row_level"], m["episode_level"]
            print(
                f"  {split:<14}{rl['tier1_accuracy']:>9.4f}{ep['macro_row_recall']:>11.4f}"
                f"{ep['macro_episode_recall']:>10.4f}{ep['anomaly_episodes_total']:>10d}"
                f"{ep['false_alerts_per_meter_day']:>14.2f}"
            )

    # Per-class detail on the hardest split, for whichever experiment ran last.
    last_key = list(exps)[-1]
    detail = exps[last_key]["splits"]["test_spatial"]["episode_level"]["per_class"]
    print(f"\nPer-class detail — {exps[last_key]['label']}, test_spatial")
    header = (
        f"  {'class':<28}{'n_ep':>6}{'row rec':>9}{'ep rec':>8}"
        f"{'ep rec t1':>11}{'med delay':>11}"
    )
    print(header)
    print("  " + "-" * (len(header) - 2))
    for cls, v in sorted(detail.items(), key=lambda kv: kv[1]["episode_recall"]):
        delay = v["median_delay_min"]
        delay_s = f"{delay:.1f}" if delay is not None else "-"
        print(
            f"  {cls:<28}{v['episodes_total']:>6d}{v['row_recall']:>9.4f}"
            f"{v['episode_recall']:>8.4f}{v['episode_recall_tier1']:>11.4f}{delay_s:>11}"
        )
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, default=2, help="correct rows required (default 2)")
    parser.add_argument("--n", type=int, default=5, help="trailing window size (default 5)")
    parser.add_argument(
        "--processed-dir", type=Path, default=None,
        help="partitioned dataset to score on (default: data/realistic/processed)",
    )
    parser.add_argument(
        "--model-dir", default=None,
        help="score a single bundle under models/ instead of the default three",
    )
    parser.add_argument(
        "--model-kind", default="hybrid", choices=("hybrid", "experimental"),
        help="which loader the --model-dir bundle needs (default hybrid)",
    )
    parser.add_argument("--report", type=Path, default=REPORT_PATH)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    experiments = EXPERIMENTS
    if args.model_dir is not None:
        experiments = ((args.model_dir, args.model_dir, args.model_dir, args.model_kind),)

    report = run_comparison(
        k=args.k, n=args.n, processed_dir=args.processed_dir, experiments=experiments
    )

    args.report.parent.mkdir(parents=True, exist_ok=True)
    with open(args.report, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    logger.info("Wrote %s", args.report)

    _print_tables(report)


if __name__ == "__main__":
    main()
