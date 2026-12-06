"""
EnergyMind Tunisia — Build the Deployed Escalator + Report Bundle
=================================================================
Fits the white-box escalator and the similar-case index on a dataset's
train/val splits, checks the escalated detector on test_spatial, and renders
sample technician reports.

Outputs (for ``--dataset v4``)::

    models/hybrid_xgb_ewma_v4/deployed_escalator.joblib   escalator + config
    models/hybrid_xgb_ewma_v4/case_index.joblib           similar past cases
    models/hybrid_xgb_ewma_v4/deployed_manifest.json      thresholds + test metrics
    reports/technician_reports_v4/                        one report per class (EN/FR/AR)
    reports/sample_technician_report.{md,html}            refreshed sample

Usage::

    python -m src.models.build_report_bundle --dataset v4
"""

from __future__ import annotations

import argparse
import html
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

from src.data.config import MODELS_DIR, PROJECT_ROOT
from src.data.loader import NeighborhoodDataLoader
from src.models.escalation_service import EscalationService
from src.models.evaluate import evaluate_split
from src.models.report_evidence import label_name
from src.models.similar_cases import SimilarCaseIndex
from src.models.technician_report import (
    generate_technician_report,
    render_report_html,
    render_report_markdown,
)
from src.models.whitebox_escalation_core import EscalationConfig, WhiteBoxEscalatedDetector
from src.models.whitebox_escalators import ShallowDecisionTreeEscalator
from src.models.xgboost_hybrid import HybridXGBoostDetector

logger = logging.getLogger(__name__)

DATASETS: Dict[str, Dict[str, Any]] = {
    "v3": {"model_dir": MODELS_DIR / "hybrid_xgb_ewma", "processed_dir": None, "reports": "technician_reports_v3"},
    "v4": {"model_dir": MODELS_DIR / "hybrid_xgb_ewma_v4", "processed_dir": PROJECT_ROOT / "data" / "v4" / "processed",
           "reports": "technician_reports_v4"},
    "v5": {"model_dir": MODELS_DIR / "hybrid_xgb_ewma_v5", "processed_dir": PROJECT_ROOT / "data" / "v5" / "processed",
           "reports": "technician_reports_v5"},
}


def _metrics(ev: Dict[str, Any]) -> Dict[str, Any]:
    keys = ("tier1_accuracy", "tier1_macro_f1", "tier2_macro_f1_present", "normal_false_alarm_rate")
    return {k: ev.get(k) for k in keys}


def build(dataset: str = "v4", sample_meters: int = 40) -> Dict[str, Any]:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    spec = DATASETS[dataset]
    model_dir: Path = spec["model_dir"]
    base = HybridXGBoostDetector.load(model_dir)
    loader = NeighborhoodDataLoader(processed_dir=spec["processed_dir"])

    df_train = loader.load_processed_split("train")
    df_val = loader.load_processed_split("val")

    config = EscalationConfig()
    esc = ShallowDecisionTreeEscalator(max_depth=5, min_samples_leaf=20, max_normal_far_budget=config.max_normal_far_budget)
    router = WhiteBoxEscalatedDetector(base, esc, config)
    router.calibrate_triggers(df_val, base.predict(df_val))
    logger.info("Triggers: tau_tier1=%.4f tau_25=%.4f", config.tau_tier1, config.tau_25)

    t0 = time.perf_counter()
    X_tr, y_tr, _ = router.build_episode_feature_table(df_train)
    meta_tr = router.last_episode_meta_.copy()
    X_va, y_va, bp_va = router.build_episode_feature_table(df_val)
    logger.info("Episode tables: train=%d val=%d (%.0fs)", len(X_tr), len(X_va), time.perf_counter() - t0)
    del df_train

    esc.fit(X_tr, y_tr, X_va, y_va, bp_va, ewma_h=base.ewma.h, ewma_lam=base.ewma.lam)
    case_index = SimilarCaseIndex().fit(X_tr, y_tr, meta=meta_tr, source=f"{dataset} train split episodes (ground-truth labels)")
    logger.info("Case index: %d cases over %d classes", len(case_index.labels_), len(set(case_index.labels_)))

    svc = EscalationService(router, case_index=case_index)
    svc.save_escalator(model_dir / "deployed_escalator.joblib")
    case_index.save(model_dir / "case_index.joblib")

    # ── Check on test_spatial: escalated vs. baseline ────────────────────────
    df_ts = loader.load_processed_split("test_spatial")
    base_ev = evaluate_split(df_ts, base.predict(df_ts), "test_spatial")
    t0 = time.perf_counter()
    preds, _, _ = router.predict_with_escalation(df_ts, compute_shap=False)
    esc_ev = evaluate_split(df_ts, preds, "test_spatial")
    logger.info("test_spatial baseline=%s escalated=%s (%.0fs)", _metrics(base_ev), _metrics(esc_ev), time.perf_counter() - t0)

    manifest = {
        "deployed_at": datetime.now(timezone.utc).isoformat(),
        "dataset": dataset,
        "base_detector": f"B_ewma ({model_dir.relative_to(PROJECT_ROOT).as_posix()})",
        "deployed_escalator": esc.name,
        "escalator_artifact": "deployed_escalator.joblib",
        "case_index_artifact": "case_index.joblib",
        "episode_tables": {"train": int(len(X_tr)), "val": int(len(X_va))},
        "case_index_size": int(len(case_index.labels_)),
        "trigger_thresholds": [t.to_dict() for t in router.trigger_thresholds_],
        "escalator_thresholds": [t.to_dict() for t in esc.get_thresholds()],
        "test_spatial": {
            "baseline": _metrics(base_ev),
            "escalated": _metrics(esc_ev),
            "escalation_rate": round(float(preds["escalated"].mean()), 4),
            "override_rate": round(float(preds["overridden"].mean()), 4),
        },
    }
    (model_dir / "deployed_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # ── Sample reports: one per final class, from held-out meters ────────────
    meters = sorted(df_ts["meter_id"].unique())[:sample_meters]
    df_s = df_ts[df_ts["meter_id"].isin(meters)]
    _, summaries, details = router.predict_with_escalation(df_s, compute_shap=True)
    write_sample_reports(dataset, summaries, details, case_index, spec["reports"])
    return manifest


def write_sample_reports(dataset: str, summaries: List[Any], details: Dict[str, Any], case_index: Any, folder: str) -> Path:
    out_dir = PROJECT_ROOT / "reports" / folder
    out_dir.mkdir(parents=True, exist_ok=True)

    # Prefer an overridden episode per class (the interesting case), else a confirmed one.
    chosen: Dict[str, Any] = {}
    for s in summaries:
        cur = chosen.get(s.final_label_25)
        if cur is None or (s.was_overridden and not cur.was_overridden):
            chosen[s.final_label_25] = s

    rows = []
    for label in sorted(chosen):
        s = chosen[label]
        det = details[s.episode_id]
        stem = f"{label}"
        for lang in ("en", "fr", "ar"):
            rep = generate_technician_report(det, lang=lang, case_index=case_index)
            (out_dir / f"{stem}.{lang}.html").write_text(render_report_html(rep), encoding="utf-8")
            if lang == "en":
                (out_dir / f"{stem}.en.md").write_text(render_report_markdown(rep), encoding="utf-8")
                (out_dir / f"{stem}.en.json").write_text(json.dumps(rep, indent=2, default=str), encoding="utf-8")
        rows.append((label, s))

    e = html.escape
    items = "".join(
        f"<tr><td>{e(label_name(lbl))}</td><td><code>{e(lbl)}</code></td><td>{e(s.meter_id)}</td>"
        f"<td>{'overridden' if s.was_overridden else 'confirmed'}</td>"
        f"<td><a href='{e(lbl)}.en.html'>EN</a> · <a href='{e(lbl)}.fr.html'>FR</a> · <a href='{e(lbl)}.ar.html'>AR</a> · "
        f"<a href='{e(lbl)}.en.md'>MD</a></td></tr>"
        for lbl, s in rows)
    (out_dir / "index.html").write_text(
        f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Technician reports ({dataset})</title>
<style>body{{font-family:system-ui,sans-serif;margin:32px;color:#0f172a}}table{{border-collapse:collapse}}td,th{{padding:6px 12px;border-bottom:1px solid #e2e8f0;text-align:left}}</style>
</head><body><h1>Sample technician reports ({dataset}, held-out meters)</h1>
<p>One episode per verdict, preferring episodes where the white-box escalator overruled the AI model.</p>
<table><tr><th>Verdict</th><th>Class</th><th>Meter</th><th>Decision</th><th>Report</th></tr>{items}</table></body></html>""",
        encoding="utf-8")

    # Refresh the top-level sample with an overridden, non-normal episode when available
    pick = next((s for lbl, s in rows if s.was_overridden and not lbl.startswith("normal")), rows[0][1] if rows else None)
    # The top-level sample stays the published v4 one; other datasets keep their samples in their folder.
    if pick is not None and dataset == "v4":
        rep = generate_technician_report(details[pick.episode_id], lang="en", case_index=case_index)
        reports = PROJECT_ROOT / "reports"
        (reports / "sample_technician_report.md").write_text(render_report_markdown(rep), encoding="utf-8")
        (reports / "sample_technician_report.html").write_text(render_report_html(rep), encoding="utf-8")
    logger.info("Wrote %d sample reports to %s", len(rows), out_dir)
    return out_dir


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", choices=sorted(DATASETS), default="v4")
    ap.add_argument("--sample-meters", type=int, default=40, help="held-out meters scanned for sample reports")
    args = ap.parse_args()
    m = build(args.dataset, args.sample_meters)
    print(json.dumps(m["test_spatial"], indent=2))


if __name__ == "__main__":
    main()
