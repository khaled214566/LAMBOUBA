"""
The fixed root-cause evaluation set
===================================
One entry per cause event, investigated at its representative meter, ten
minutes into the episode (or at its last minute if it is shorter). Only events
that the detector never trained on are eligible: the representative is a
held-out meter, or the anchor falls in the last-days test window.

The detector's own prediction at the anchor is stored with each entry, so the
rule baseline can be re-scored without reloading the detector. Events the
detector puts outside the six families (for example ``normal``) cannot be
investigated and are left out; their count is reported.
"""

from __future__ import annotations

import random
from collections import defaultdict
from typing import Any, Dict, List, Sequence

import pandas as pd

from src.data_gen.v5.causes import LABEL_FAMILY


def anchor_of(start_ts: str, end_ts: str) -> pd.Timestamp:
    s, e = pd.Timestamp(start_ts), pd.Timestamp(end_ts)
    return s + pd.Timedelta(minutes=min(10, int((e - s).total_seconds() // 60) - 1))


def eligible_events(answer_key: pd.DataFrame, held_out: Sequence[str], test_cutoff: str) -> List[Dict[str, Any]]:
    held = set(held_out)
    cutoff = pd.Timestamp(test_cutoff)
    out = []
    for ev in answer_key.itertuples(index=False):
        anchor = anchor_of(ev.start_ts, ev.end_ts)
        if ev.representative not in held and anchor < cutoff:
            continue
        out.append({
            "episode_key": f"{ev.representative}@{anchor.isoformat()}",
            "event_id": ev.event_id, "meter": ev.representative, "anchor_ts": anchor.isoformat(),
            "true_label": ev.label, "true_family": ev.family, "true_cause": ev.cause,
            "is_trap": bool(ev.is_trap), "trap_kind": ev.trap_kind if ev.is_trap else None,
            "cross_family": bool(ev.cross_family),
        })
    return out


def build_eval_set(eligible: List[Dict[str, Any]], predictions: Dict[str, str], n_target: int = 200,
                   n_traps: int = 30, seed: int = 5) -> List[Dict[str, Any]]:
    """Stratified by cause, about ``n_traps`` traps, and every eligible cross-family trap."""
    rng = random.Random(seed)
    pool = []
    for e in eligible:
        pred = predictions.get(e["event_id"])
        if pred not in LABEL_FAMILY:
            continue
        pool.append({**e, "predicted_label": pred, "predicted_family": LABEL_FAMILY[pred]})

    chosen: Dict[str, Dict[str, Any]] = {}
    for e in pool:
        if e["cross_family"]:
            chosen[e["event_id"]] = e

    traps = defaultdict(list)
    for e in pool:
        if e["is_trap"] and not e["cross_family"]:
            traps[e["trap_kind"]].append(e)
    for lst in traps.values():
        rng.shuffle(lst)
    kinds = sorted(traps)
    while sum(x["is_trap"] for x in chosen.values()) < n_traps and any(traps[k] for k in kinds):
        for k in kinds:
            if traps[k] and sum(x["is_trap"] for x in chosen.values()) < n_traps:
                e = traps[k].pop()
                chosen[e["event_id"]] = e

    groups = defaultdict(list)
    for e in pool:
        if not e["is_trap"]:
            groups[e["true_cause"]].append(e)
    for lst in groups.values():
        rng.shuffle(lst)
    causes = sorted(groups)
    while len(chosen) < n_target and any(groups[c] for c in causes):
        for c in causes:
            if groups[c] and len(chosen) < n_target:
                e = groups[c].pop()
                chosen[e["event_id"]] = e
    return sorted(chosen.values(), key=lambda e: (e["true_family"], e["true_cause"], e["event_id"]))
