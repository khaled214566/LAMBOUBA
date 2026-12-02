"""
EnergyMind Tunisia — Per-Scenario Evaluation Charts & Metrics Table
===================================================================
Loads the trained HybridXGBoostDetector, computes per-scenario accuracy (recall),
precision, F1, and support for all 25 classes on test_spatial and test_temporal,
and exports pandas-driven matplotlib charts + CSV table into reports/evaluation_charts/.
"""

from pathlib import Path
from typing import Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import classification_report

from src.data.config import MODELS_DIR, PROJECT_ROOT, TIER1_TARGET_MAP
from src.data.loader import NeighborhoodDataLoader
from src.models.xgboost_hybrid import HybridXGBoostDetector

REPORTS_DIR = PROJECT_ROOT / "reports" / "evaluation_charts"

TIER1_COLORS: Dict[str, str] = {
    "NORMAL": "#2ca02c",
    "FALSIFICATION_ATTACK": "#d62728",
    "GENUINE_GRID_EVENT": "#1f77b4",
    "EQUIPMENT_FAULT": "#ff7f0e",
    "DATA_QUALITY_ISSUE": "#9467bd",
}


def compute_per_class_df(df_eval: pd.DataFrame, preds_df: pd.DataFrame, split_label: str) -> pd.DataFrame:
    y_true = df_eval["label_25"].astype(str).to_numpy()
    y_pred = preds_df["pred_label_25"].astype(str).to_numpy()
    all_25 = sorted(set(y_true) | set(y_pred))

    rep = classification_report(y_true, y_pred, labels=all_25, output_dict=True, zero_division=0)
    rows: List[Dict] = []
    for cls in sorted(df_eval["label_25"].unique()):
        m = rep[cls]
        rows.append(
            {
                "scenario": cls,
                "tier1_group": TIER1_TARGET_MAP.get(cls, "UNKNOWN"),
                f"{split_label}_recall_pct": round(m["recall"] * 100.0, 2),
                f"{split_label}_precision_pct": round(m["precision"] * 100.0, 2),
                f"{split_label}_f1_pct": round(m["f1-score"] * 100.0, 2),
                f"{split_label}_support": int(m["support"]),
            }
        )
    return pd.DataFrame(rows)


def generate_all_charts(output_dir: Path = REPORTS_DIR) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    loader = NeighborhoodDataLoader()
    detector = HybridXGBoostDetector.load(MODELS_DIR / "hybrid_xgb_cusum")

    df_spatial = loader.load_processed_split("test_spatial")
    preds_spatial = detector.predict(df_spatial)
    df_sp_metrics = compute_per_class_df(df_spatial, preds_spatial, "test_spatial")

    df_temporal = loader.load_processed_split("test_temporal")
    preds_temporal = detector.predict(df_temporal)
    df_tm_metrics = compute_per_class_df(df_temporal, preds_temporal, "test_temporal")

    merged = df_sp_metrics.merge(
        df_tm_metrics.drop(columns=["tier1_group"]),
        on="scenario",
        how="left",
    ).sort_values(["test_spatial_recall_pct", "scenario"], ascending=[True, True]).reset_index(drop=True)

    # Save full CSV table
    csv_path = output_dir / "per_class_metrics.csv"
    merged.to_csv(csv_path, index=False)

    # ── Chart 1: All 25 Scenarios Accuracy (Recall) on test_spatial ───────────
    fig, ax = plt.subplots(figsize=(12, 9))
    colors = [TIER1_COLORS.get(g, "#7f7f7f") for g in merged["tier1_group"]]
    bars = ax.barh(merged["scenario"], merged["test_spatial_recall_pct"], color=colors, edgecolor="black", linewidth=0.4)

    for bar, val, sup in zip(bars, merged["test_spatial_recall_pct"], merged["test_spatial_support"]):
        ax.text(
            min(val + 1.0, 101.0),
            bar.get_y() + bar.get_height() / 2.0,
            f"{val:.1f}% (n={sup:,})",
            va="center",
            fontsize=8.5,
        )

    ax.set_xlim(0, 118)
    ax.set_xlabel("Scenario Accuracy / Recall (%)")
    ax.set_title("Hybrid XGBoost + Causal CUSUM: Per-Scenario Accuracy Across All 25 Classes (test_spatial, 10 Unseen Meters)")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    # Legend for Tier-1 groups
    handles = [
        plt.Rectangle((0, 0), 1, 1, color=c, label=g)
        for g, c in TIER1_COLORS.items()
    ]
    ax.legend(handles=handles, title="Tier-1 Macro Group", loc="lower right", fontsize=8.5)
    plt.tight_layout()
    plt.savefig(output_dir / "all_25_scenarios_recall.png", dpi=160)
    plt.close(fig)

    # ── Chart 2: test_spatial vs test_temporal Comparison ────────────────────
    comp_df = merged.set_index("scenario")[["test_spatial_recall_pct", "test_temporal_recall_pct"]].fillna(0.0)
    ax2 = comp_df.plot(
        kind="barh",
        figsize=(12, 10),
        color=["#1f77b4", "#ff7f0e"],
        width=0.75,
        edgecolor="black",
        linewidth=0.3,
    )
    ax2.set_xlim(0, 112)
    ax2.set_xlabel("Scenario Accuracy / Recall (%)  [0% = Absent in Day 7 test_temporal]")
    ax2.set_title("Per-Scenario Accuracy Comparison: test_spatial (25/25) vs. test_temporal (23/25)")
    ax2.grid(axis="x", linestyle="--", alpha=0.4)
    ax2.legend(["test_spatial (10 Unseen Meters)", "test_temporal (Day 7 Known Meters)"], loc="lower right")
    plt.tight_layout()
    plt.savefig(output_dir / "test_spatial_vs_temporal.png", dpi=160)
    plt.close(ax2.figure)

    # ── Chart 3: F1-Score by Scenario (test_spatial) ─────────────────────────
    merged_f1 = merged.sort_values("test_spatial_f1_pct", ascending=True)
    fig3, ax3 = plt.subplots(figsize=(12, 9))
    colors_f1 = [TIER1_COLORS.get(g, "#7f7f7f") for g in merged_f1["tier1_group"]]
    bars_f1 = ax3.barh(merged_f1["scenario"], merged_f1["test_spatial_f1_pct"], color=colors_f1, edgecolor="black", linewidth=0.4)
    for bar, val in zip(bars_f1, merged_f1["test_spatial_f1_pct"]):
        ax3.text(min(val + 1.0, 101.0), bar.get_y() + bar.get_height() / 2.0, f"{val:.1f}%", va="center", fontsize=8.5)
    ax3.set_xlim(0, 112)
    ax3.set_xlabel("F1-Score (%)")
    ax3.set_title("Hybrid XGBoost + Causal CUSUM: Per-Scenario F1-Score Across All 25 Classes (test_spatial)")
    ax3.grid(axis="x", linestyle="--", alpha=0.4)
    ax3.legend(handles=handles, title="Tier-1 Macro Group", loc="lower right", fontsize=8.5)
    plt.tight_layout()
    plt.savefig(output_dir / "all_25_scenarios_f1.png", dpi=160)
    plt.close(fig3)

    print(merged.sort_values("test_spatial_recall_pct", ascending=False).to_string(index=False))
    return output_dir


if __name__ == "__main__":
    out = generate_all_charts()
    print(f"\nCharts and metrics saved to: {out}")
