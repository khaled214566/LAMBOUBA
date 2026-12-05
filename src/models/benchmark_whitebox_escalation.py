"""
EnergyMind Tunisia — Side-by-Side White-Box Escalation Benchmark
================================================================
Benchmarks B_ewma baseline vs. all 4 white-box escalation architectures on
val, test_temporal, and test_spatial, and exports:
  - reports/whitebox_escalation_benchmark.json
  - reports/sample_technician_report.html
  - reports/sample_technician_report.md
"""

from __future__ import annotations

import html
import json
import logging
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

from src.data.config import MODELS_DIR, PROJECT_ROOT
from src.data.loader import NeighborhoodDataLoader
from src.models.escalation_service import EscalationService
from src.models.evaluate import evaluate_split
from src.models.technician_report import (
    generate_technician_report,
    render_report_html,
    render_report_markdown,
)
from src.models.whitebox_escalation_core import (
    DEFAULT_TARGETED_CLASSES,
    EscalationConfig,
    WhiteBoxEscalatedDetector,
    compute_anchor_treeshap,
)
from src.models.whitebox_escalators import (
    CalibratedScorecardEscalator,
    PhysicsEwmaRuleEngine,
    PrototypeCaseMatcherEscalator,
    ShallowDecisionTreeEscalator,
)
from src.models.xgboost_hybrid import HybridXGBoostDetector

logger = logging.getLogger(__name__)


def _targeted_metrics(df_eval: pd.DataFrame, preds_df: pd.DataFrame) -> Dict[str, Any]:
    y_true = df_eval["label_25"].astype(str).to_numpy()
    y_pred = preds_df["pred_label_25"].astype(str).to_numpy()
    out: Dict[str, Any] = {}
    f1s: List[float] = []
    for cls in DEFAULT_TARGETED_CLASSES:
        mask = y_true == cls
        if not np.any(mask):
            out[cls] = "ABSENT"
            continue
        tp = int(np.sum((y_true == cls) & (y_pred == cls)))
        fp = int(np.sum((y_true != cls) & (y_pred == cls)))
        fn = int(np.sum((y_true == cls) & (y_pred != cls)))
        rec = tp / max(tp + fn, 1)
        prec = tp / max(tp + fp, 1)
        f1 = (2 * prec * rec) / max(prec + rec, 1e-9)
        f1s.append(f1)
        out[cls] = {"recall": round(rec, 4), "precision": round(prec, 4), "f1": round(f1, 4)}
    out["targeted_macro_f1"] = round(float(np.mean(f1s)), 4) if f1s else 0.0
    return out


def run_benchmark() -> Dict[str, Any]:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    base_detector = HybridXGBoostDetector.load(MODELS_DIR / "hybrid_xgb_ewma")
    loader = NeighborhoodDataLoader()

    df_train = loader.load_processed_split("train")
    df_val = loader.load_processed_split("val")
    df_tt = loader.load_processed_split("test_temporal")
    df_ts = loader.load_processed_split("test_spatial")

    config = EscalationConfig()
    dummy_router = WhiteBoxEscalatedDetector(base_detector, PhysicsEwmaRuleEngine(config), config)
    base_preds_val = base_detector.predict(df_val)
    dummy_router.calibrate_triggers(df_val, base_preds_val)
    logger.info(f"Calibrated triggers: tau_tier1={config.tau_tier1}, tau_25={config.tau_25}")

    logger.info("Building causal 15-min episode feature tables on train & val...")
    X_ep_train, y_ep_train, _ = dummy_router.build_episode_feature_table(df_train)
    X_ep_val, y_ep_val, bp_ep_val = dummy_router.build_episode_feature_table(df_val)
    logger.info(f"Episode tables: train={len(X_ep_train)}, val={len(X_ep_val)}")

    escalators = [
        PhysicsEwmaRuleEngine(config),
        ShallowDecisionTreeEscalator(max_depth=5, min_samples_leaf=20, max_normal_far_budget=config.max_normal_far_budget),
        CalibratedScorecardEscalator(max_normal_far_budget=config.max_normal_far_budget),
        PrototypeCaseMatcherEscalator(max_normal_far_budget=config.max_normal_far_budget),
    ]

    results: Dict[str, Any] = {
        "base_model": "B_ewma",
        "trigger_thresholds": [t.to_dict() for t in dummy_router.trigger_thresholds_],
        "baseline": {},
        "options": {},
    }

    splits = {"val": df_val, "test_temporal": df_tt, "test_spatial": df_ts}

    for s_name, s_df in splits.items():
        bp = base_detector.predict(s_df)
        ev = evaluate_split(s_df, bp, s_name)
        ev["targeted"] = _targeted_metrics(s_df, bp)
        results["baseline"][s_name] = ev

    sample_report_saved = False
    reports_dir = PROJECT_ROOT / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    opt_models_dir = MODELS_DIR / "hybrid_xgb_ewma" / "whitebox_options"
    opt_models_dir.mkdir(parents=True, exist_ok=True)

    for esc in escalators:
        t0 = time.perf_counter()
        esc.fit(
            X_ep_train,
            y_ep_train,
            X_ep_val,
            y_ep_val,
            bp_ep_val,
            ewma_h=base_detector.ewma.h,
            ewma_lam=base_detector.ewma.lam,
        )
        fit_s = round(time.perf_counter() - t0, 3)

        wrapper = WhiteBoxEscalatedDetector(base_detector, esc, config)
        EscalationService(wrapper).save_escalator(opt_models_dir / f"{esc.name}.joblib")
        opt_res: Dict[str, Any] = {
            "fit_time_s": fit_s,
            "thresholds": [t.to_dict() for t in esc.get_thresholds()],
            "splits": {},
        }

        for s_name, s_df in splits.items():
            # Skip per-episode TreeSHAP during bulk benchmark for speed; compute TreeSHAP for sample report
            preds_df, summaries, details = wrapper.predict_with_escalation(s_df, compute_shap=False)
            ev = evaluate_split(s_df, preds_df, s_name)
            ev["targeted"] = _targeted_metrics(s_df, preds_df)
            ev["escalation_rate"] = round(float(preds_df["escalated"].mean()), 4)
            ev["override_rate"] = round(float(preds_df["overridden"].mean()), 4)
            ev["episodes_count"] = len(summaries)
            opt_res["splits"][s_name] = ev

            if not sample_report_saved and s_name == "test_spatial" and summaries:
                target_ep = next((s.episode_id for s in summaries if s.was_overridden or s.final_label_25 == "meter_drift"), summaries[0].episode_id)
                det = details[target_ep]
                anchor_row = det["window_df"].iloc[[-1]]
                det["decision"].top_shap_features = compute_anchor_treeshap(
                    base_detector, anchor_row, det["baseline"]["pred_label_25"]
                )
                rep = generate_technician_report(det)
                (reports_dir / "sample_technician_report.md").write_text(render_report_markdown(rep), encoding="utf-8")
                (reports_dir / "sample_technician_report.html").write_text(render_report_html(rep), encoding="utf-8")
                sample_report_saved = True

        results["options"][esc.name] = opt_res
        ts_m = opt_res["splits"]["test_spatial"]
        logger.info(
            f"[{esc.name}] test_spatial: T1_F1={ts_m['tier1_macro_f1']}, "
            f"T2_F1={ts_m['tier2_macro_f1_present']}, FAR={ts_m['normal_false_alarm_rate']}, "
            f"targeted_F1={ts_m['targeted']['targeted_macro_f1']}, "
            f"drift_rec={ts_m['key_class_recalls']['meter_drift']}"
        )

    out_path = reports_dir / "whitebox_escalation_benchmark.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    _write_comparison_html(results, reports_dir / "whitebox_escalation_comparison.html")
    logger.info(f"Saved benchmark to {out_path}")
    return results


def _write_comparison_html(results: Dict[str, Any], out_html: Path) -> None:
    e = html.escape
    rows = []
    for split in ["val", "test_temporal", "test_spatial"]:
        entries = [("B_ewma (Baseline)", results["baseline"][split], 0.0, 0.0)]
        for oname, oval in results["options"].items():
            sp = oval["splits"][split]
            entries.append((oname, sp, sp.get("escalation_rate", 0.0), sp.get("override_rate", 0.0)))
        for name, sp, esc_r, ov_r in entries:
            rows.append(
                f"<tr><td>{e(split)}</td><td><b>{e(name)}</b></td>"
                f"<td>{sp['tier1_macro_f1']:.4f}</td><td>{sp['tier2_macro_f1_present']:.4f}</td>"
                f"<td>{sp['normal_false_alarm_rate']:.4f}</td><td>{sp['targeted']['targeted_macro_f1']:.4f}</td>"
                f"<td>{sp['key_class_recalls']['meter_drift']}</td><td>{esc_r:.4f}</td><td>{ov_r:.4f}</td></tr>"
            )

    thr_rows = []
    for oname, oval in results["options"].items():
        for t in oval["thresholds"]:
            thr_rows.append(
                f"<tr><td>{e(oname)}</td><td><code>{e(t['name'])}</code></td><td><code>{t['value']}</code></td>"
                f"<td>{e(t['source_type'])}</td><td><code>{e(t['formula'])}</code></td><td>{e(t['justification'])}</td></tr>"
            )

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>White-Box Escalation Benchmark</title>
<style>
body {{ font-family: system-ui, sans-serif; background:#0f172a; color:#e2e8f0; margin:24px; }}
.wrap {{ max-width:1100px; margin:auto; }}
h1,h2 {{ color:#f8fafc; }}
table {{ width:100%; border-collapse:collapse; margin:16px 0; background:#1e293b; border-radius:8px; overflow:hidden; }}
th,td {{ padding:8px 10px; border-bottom:1px solid #334155; text-align:left; font-size:13px; }}
th {{ background:#0284c7; color:#fff; }}
code {{ background:#0f172a; padding:2px 6px; border-radius:4px; color:#38bdf8; }}
</style></head><body><div class="wrap">
<h1>White-Box Escalation Architecture Benchmark (on B_ewma)</h1>
<p>Side-by-side comparison of 4 transparent escalation architectures with zero black-box decisions.
See <a href="sample_technician_report.html" style="color:#38bdf8;">Sample Technician Field Report</a>.</p>
<h2>1. Performance Across Splits</h2>
<table><tr><th>Split</th><th>Architecture</th><th>T1 Macro-F1</th><th>T2 Macro-F1</th><th>NORMAL FAR</th><th>Targeted F1</th><th>meter_drift Recall</th><th>Escalation Rate</th><th>Override Rate</th></tr>
{''.join(rows)}
</table>
<h2>2. Threshold Provenance (Why Every Threshold Has Its Exact Value)</h2>
<table><tr><th>Architecture</th><th>Threshold</th><th>Value</th><th>Source</th><th>Formula</th><th>Justification</th></tr>
{''.join(thr_rows)}
</table>
</div></body></html>"""
    out_html.write_text(page, encoding="utf-8")


if __name__ == "__main__":
    run_benchmark()
