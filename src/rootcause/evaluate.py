"""
Root-cause evaluation harness (no API key needed)
=================================================
Scores the rule baseline on the whole fixed eval set and writes
``reports/root_cause_eval_v5.json`` and a short HTML summary.

Scoring (spec §7):

* **Group A**, where the classifier's family is right: correct when the true cause
  is named. Top-2 also accepts the runner-up. ``family_looks_wrong`` counts as wrong.
* **Group B**, where the classifier's family is wrong: correct only when the
  answer is ``family_looks_wrong``. Bonus: is the suggested family right?

Usage::

    python -m src.rootcause.evaluate --build-eval-set   # first time: fix the eval set
    python -m src.rootcause.evaluate                    # re-score the rule baseline
"""

from __future__ import annotations

import argparse
import html
import json
import logging
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import pandas as pd

from src.data.config import MODELS_DIR, PROJECT_ROOT
from src.data_gen.v5 import knobs
from src.data_gen.v5.causes import candidates
from src.rootcause.verdict import FAMILY_LOOKS_WRONG, Verdict

logger = logging.getLogger(__name__)

V5_DIR = PROJECT_ROOT / "data" / "v5"
EVAL_SET_PATH = V5_DIR / "root_cause_eval_set.json"
REPORT_JSON = PROJECT_ROOT / "reports" / "root_cause_eval_v5.json"
REPORT_HTML = PROJECT_ROOT / "reports" / "root_cause_eval_v5.html"
SHOWCASE_JSON = PROJECT_ROOT / "reports" / "root_cause_showcase" / "showcase.json"


def _mean(xs: Sequence[float]) -> Optional[float]:
    return round(sum(xs) / len(xs), 4) if xs else None


def score(entries: Sequence[Dict[str, Any]], verdicts: Sequence[Verdict]) -> Dict[str, Any]:
    a = [(e, v) for e, v in zip(entries, verdicts) if e["predicted_family"] == e["true_family"]]
    b = [(e, v) for e, v in zip(entries, verdicts) if e["predicted_family"] != e["true_family"]]

    def top1(pairs):
        return _mean([float(v.cause == e["true_cause"]) for e, v in pairs])

    def top2(pairs):
        return _mean([float(e["true_cause"] in (v.cause, v.runner_up)) for e, v in pairs])

    per_family = {}
    by_fam = defaultdict(list)
    for e, v in a:
        by_fam[e["true_family"]].append((e, v))
    majority_hits = []
    for fam, pairs in sorted(by_fam.items()):
        maj, _ = Counter(e["true_cause"] for e, _ in pairs).most_common(1)[0]
        majority_hits += [float(e["true_cause"] == maj) for e, _ in pairs]
        per_family[fam] = {"n": len(pairs), "top1": top1(pairs), "top2": top2(pairs), "majority_cause": maj,
                           "chance": round(1.0 / (len(candidates(fam)) + 1), 4)}
    detected = [(e, v) for e, v in b if v.cause == FAMILY_LOOKS_WRONG]
    return {
        "n": len(entries),
        "group_a": {
            "n": len(a), "top1": top1(a), "top2": top2(a),
            "chance": _mean([1.0 / (len(candidates(e["true_family"])) + 1) for e, _ in a]),
            "majority": _mean(majority_hits),
            "traps": {"n": sum(e["is_trap"] for e, _ in a), "top1": top1([p for p in a if p[0]["is_trap"]])},
            "non_traps": {"n": sum(not e["is_trap"] for e, _ in a),
                          "top1": top1([p for p in a if not p[0]["is_trap"]])},
            "false_family_alarm": _mean([float(v.cause == FAMILY_LOOKS_WRONG) for _, v in a]),
            "per_family": per_family,
        },
        "group_b": {
            "n": len(b),
            "mismatch_detected": _mean([float(v.cause == FAMILY_LOOKS_WRONG) for _, v in b]),
            "suggested_family_correct": _mean([float(v.suggested_family == e["true_family"]) for e, v in detected]),
            "cross_family_n": sum(e["cross_family"] for e, _ in b),
        },
    }


# ── building the eval set (needs the v5 detector) ────────────────────────────

def detector_predictions(eligible: List[Dict[str, Any]]) -> Dict[str, str]:
    from src.data.loader import NeighborhoodDataLoader
    from src.models.xgboost_hybrid import HybridXGBoostDetector

    det = HybridXGBoostDetector.load(MODELS_DIR / "hybrid_xgb_ewma_v5")
    loader = NeighborhoodDataLoader(processed_dir=V5_DIR / "processed")
    want = {(e["meter"], e["anchor_ts"]): e["event_id"] for e in eligible}
    meters = {m for m, _ in want}
    out: Dict[str, str] = {}
    for split in ("test_spatial", "test_temporal"):
        df = loader.load_processed_split(split)
        df = df[df["meter_id"].isin(meters)].reset_index(drop=True)
        if df.empty:
            continue
        pred = det.predict(df)
        ts = pd.to_datetime(df["event_timestamp"], utc=True).map(lambda t: t.isoformat())
        for m, t, p in zip(df["meter_id"], ts, pred["pred_label_25"]):
            ev = want.get((m, t))
            if ev is not None:
                out[ev] = str(p)
    return out


def build_and_save_eval_set(n_target: int = 200) -> Dict[str, Any]:
    from src.rootcause.eval_set import build_eval_set, eligible_events

    manifest = json.loads((V5_DIR / "splits_manifest.json").read_text(encoding="utf-8"))
    key = pd.read_parquet(V5_DIR / "answer_key" / "root_causes.parquet")
    elig = eligible_events(key, manifest["meters"]["held_out_meters"], manifest["temporal_cutoffs"]["test_start"])
    preds = detector_predictions(elig)
    entries = build_eval_set(elig, preds, n_target=n_target)
    payload = {
        "built_at": datetime.now(timezone.utc).isoformat(),
        "n_eligible": len(elig),
        "n_out_of_scope_prediction": sum(1 for e in elig if preds.get(e["event_id"]) not in
                                         {"device_fault", "meter_drift", "constant_bias", "overvoltage",
                                          "undervoltage", "power_cut", "dropout", "missing_data",
                                          "tamper_magnetic"}),
        "entries": entries,
    }
    EVAL_SET_PATH.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    logger.info("Eval set: %d entries (%d eligible events)", len(entries), len(elig))
    return payload


# ── running and reporting ───────────────────────────────────────────────────

def run_rule_baseline(entries: Sequence[Dict[str, Any]], store=None) -> List[Verdict]:
    from src.rootcause.rule_baseline import rule_investigate
    from src.rootcause.store import V5Store
    from src.rootcause.tools import InvestigationTools

    store = store or V5Store()
    out = []
    for i, e in enumerate(entries, 1):
        t = InvestigationTools(store, e["meter"], pd.Timestamp(e["anchor_ts"]))
        out.append(rule_investigate(t, e["predicted_label"]))
        if i % 25 == 0:
            logger.info("rule baseline: %d/%d", i, len(entries))
    return out


def _knob_snapshot() -> Dict[str, Any]:
    return {k: getattr(knobs, k) for k in dir(knobs) if k.isupper()}


def write_reports(entries, verdicts, scores) -> None:
    prev = json.loads(REPORT_JSON.read_text(encoding="utf-8")) if REPORT_JSON.exists() else {}
    log = prev.get("tuning_log", [])
    log.append({"at": datetime.now(timezone.utc).isoformat(), "knobs": _knob_snapshot(),
                "group_a_top1": scores["group_a"]["top1"], "chance": scores["group_a"]["chance"]})
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "eval_set": str(EVAL_SET_PATH.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        "rule_baseline": scores,
        "per_entry": [{"event_id": e["event_id"], "true_cause": e["true_cause"], "true_family": e["true_family"],
                       "predicted_label": e["predicted_label"], "is_trap": e["is_trap"],
                       "cross_family": e["cross_family"], "rule_cause": v.cause, "rule_runner_up": v.runner_up,
                       "rule_suggested_family": v.suggested_family} for e, v in zip(entries, verdicts)],
        "tuning_log": log,
    }
    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    REPORT_HTML.write_text(render_html(scores), encoding="utf-8")


def _pct(x: Optional[float]) -> str:
    return "—" if x is None else f"{100 * x:.1f} %"


def render_html(scores: Dict[str, Any]) -> str:
    a, b = scores["group_a"], scores["group_b"]
    fam_rows = "".join(
        f"<tr><td>{f}</td><td>{d['n']}</td><td>{_pct(d['top1'])}</td><td>{_pct(d['top2'])}</td>"
        f"<td>{_pct(d['chance'])}</td><td>{html.escape(d['majority_cause'])}</td></tr>"
        for f, d in a["per_family"].items())
    showcase = ""
    if SHOWCASE_JSON.exists():
        sc = json.loads(SHOWCASE_JSON.read_text(encoding="utf-8"))
        rows = "".join(
            f"<tr><td>{html.escape(r['event_id'])}</td><td>{html.escape(r['true_cause'])}</td>"
            f"<td>{html.escape(str(r['llm']['cause']))}</td><td>{html.escape(r['llm']['source'])}</td>"
            f"<td>{html.escape(str(r['rule']['cause']))}</td><td>{r['tool_calls']}</td>"
            f"<td>{r['latency_s']} s</td></tr>" for r in sc.get("runs", []))
        showcase = (f"<h2>LLM showcase ({len(sc.get('runs', []))} Groq runs, model {html.escape(sc.get('model', ''))})"
                    f"</h2><p>No accuracy is claimed from these runs; they show the investigation end to end.</p>"
                    f"<table><tr><th>Event</th><th>True cause</th><th>LLM</th><th>Source</th><th>Rule</th>"
                    f"<th>Tool calls</th><th>Latency</th></tr>{rows}</table>")
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Root-cause evaluation (v5)</title>
<style>body{{font:15px/1.5 system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#1f2933}}
table{{border-collapse:collapse;width:100%;margin:1rem 0}}td,th{{border-bottom:1px solid #d9e2ec;padding:.35rem .5rem;
text-align:left}}th{{background:#f0f4f8}}.k{{font-size:1.6rem;font-weight:600}}</style></head><body>
<h1>Root-cause evaluation on v5: rule baseline</h1>
<p>{scores['n']} eval episodes. Group A: the classifier's family is right ({a['n']}).
Group B: the family is wrong ({b['n']}).</p>
<table><tr><th>Group A metric</th><th>Value</th></tr>
<tr><td>Top-1 (true cause named)</td><td class="k">{_pct(a['top1'])}</td></tr>
<tr><td>Top-2 (cause or runner-up)</td><td>{_pct(a['top2'])}</td></tr>
<tr><td>Chance (one of k+1 candidates)</td><td>{_pct(a['chance'])}</td></tr>
<tr><td>Majority cause per family</td><td>{_pct(a['majority'])}</td></tr>
<tr><td>Traps ({a['traps']['n']})</td><td>{_pct(a['traps']['top1'])}</td></tr>
<tr><td>Non-traps ({a['non_traps']['n']})</td><td>{_pct(a['non_traps']['top1'])}</td></tr>
<tr><td>Said "family looks wrong" when it was right</td><td>{_pct(a['false_family_alarm'])}</td></tr></table>
<h2>Per family</h2><table><tr><th>Family</th><th>n</th><th>Top-1</th><th>Top-2</th><th>Chance</th>
<th>Majority cause</th></tr>{fam_rows}</table>
<h2>Group B: classifier family wrong</h2><table><tr><th>Metric</th><th>Value</th></tr>
<tr><td>Episodes</td><td>{b['n']} ({b['cross_family_n']} cross-family traps)</td></tr>
<tr><td>Mismatch detected</td><td>{_pct(b['mismatch_detected'])}</td></tr>
<tr><td>Suggested family correct (of detected)</td><td>{_pct(b['suggested_family_correct'])}</td></tr></table>
{showcase}</body></html>"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build-eval-set", action="store_true", help="rebuild the fixed eval set (needs the detector)")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    if args.build_eval_set or not EVAL_SET_PATH.exists():
        build_and_save_eval_set()
    entries = json.loads(EVAL_SET_PATH.read_text(encoding="utf-8"))["entries"]
    verdicts = run_rule_baseline(entries)
    scores = score(entries, verdicts)
    write_reports(entries, verdicts, scores)
    print(json.dumps({k: scores[k] for k in ("n", "group_a", "group_b")}, indent=1))


if __name__ == "__main__":
    main()
