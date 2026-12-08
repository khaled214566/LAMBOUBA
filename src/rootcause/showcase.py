"""
Root-cause showcase: a handful of live LLM investigations
==========================================================
Runs the LLM investigator on at most six fixed eval-set episodes (≥ 4 families,
≥ 2 traps, ≥ 1 cross-family trap), next to the rule baseline and the true
cause, and writes ``reports/root_cause_showcase/showcase.json`` plus one audit
file per episode (the full message log). It demonstrates the investigation end
to end; six runs support no accuracy claim.

Usage::

    Set AGENTROUTER_API_KEY (or OPENAI_API_KEY for direct OpenAI) in the repository-root .env file.
    python -m src.rootcause.showcase [--limit N] [--allow-more]
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

import pandas as pd

from src.data.config import PROJECT_ROOT

logger = logging.getLogger(__name__)

CAP = 6
SHOWCASE_DIR = PROJECT_ROOT / "reports" / "root_cause_showcase"


def pick_showcase(entries: Sequence[Dict[str, Any]], k: int = CAP,
                  with_rule_answer: Optional[set] = None) -> List[Dict[str, Any]]:
    """Deterministic pick covering ≥ 4 families, ≥ 2 traps and ≥ 1 cross-family trap."""
    pool = sorted((e for e in entries if with_rule_answer is None or e["event_id"] in with_rule_answer),
                  key=lambda e: e["event_id"])
    chosen: List[Dict[str, Any]] = []

    def take(e: Dict[str, Any]) -> None:
        if len(chosen) < k and all(c["event_id"] != e["event_id"] for c in chosen):
            chosen.append(e)

    cross = [e for e in pool if e["cross_family"]]
    if cross:
        take(cross[0])
    for e in pool:  # traps from families not yet shown
        if sum(c["is_trap"] for c in chosen) >= 2:
            break
        if e["is_trap"] and not e["cross_family"] and e["true_family"] not in {c["true_family"] for c in chosen}:
            take(e)
    for e in pool:  # any trap, if families ran out
        if sum(c["is_trap"] for c in chosen) >= 2:
            break
        if e["is_trap"]:
            take(e)
    for fam in sorted({e["true_family"] for e in pool}):  # one plain case per missing family
        if fam not in {c["true_family"] for c in chosen}:
            plain = [e for e in pool if e["true_family"] == fam and not e["is_trap"]] or \
                    [e for e in pool if e["true_family"] == fam]
            take(plain[0])
    for e in pool:
        take(e)
    return sorted(chosen, key=lambda e: e["event_id"])


def _fail(code: int, msg: str) -> None:
    print(msg, file=sys.stderr)
    raise SystemExit(code)


def main(argv: Optional[Sequence[str]] = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=CAP, help=f"number of LLM investigations (default {CAP})")
    ap.add_argument("--allow-more", action="store_true", help=f"allow more than {CAP} runs")
    args = ap.parse_args(argv)

    if args.limit > CAP and not args.allow_more:
        _fail(2, f"Showcase is capped at {CAP} LLM runs; pass --allow-more to exceed it.")

    from src.rootcause.llm_client import InvestigationCache, configured_clients

    clients = configured_clients()
    if not clients:
        _fail(3, "Set AGENTROUTER_API_KEY or OPENAI_API_KEY in the repository-root .env to run the showcase.")

    from src.rootcause.evaluate import EVAL_SET_PATH, REPORT_JSON
    from src.rootcause.investigator import CaseContext, investigate, system_prompt
    from src.rootcause.rule_baseline import rule_investigate
    from src.rootcause.store import V5Store
    from src.rootcause.tools import InvestigationTools

    if not EVAL_SET_PATH.exists() or not REPORT_JSON.exists():
        _fail(4, "Build the eval set and the rule baseline first: python -m src.rootcause.evaluate --build-eval-set")
    entries = json.loads(EVAL_SET_PATH.read_text(encoding="utf-8"))["entries"]
    rule_ids = {r["event_id"] for r in json.loads(REPORT_JSON.read_text(encoding="utf-8"))["per_entry"]}
    picked = pick_showcase(entries, k=min(args.limit, len(entries)), with_rule_answer=rule_ids)

    store, cache = V5Store(), InvestigationCache()
    models = {client.provider: client.model for client in clients}
    SHOWCASE_DIR.mkdir(parents=True, exist_ok=True)
    runs: List[Dict[str, Any]] = []
    for e in picked:
        anchor = pd.Timestamp(e["anchor_ts"])
        ctx = CaseContext(meter=e["meter"], anchor=anchor, predicted_label=e["predicted_label"],
                          report={"label": e["predicted_label"]}, lang="en", episode_key=e["episode_key"])
        t0 = time.perf_counter()
        llm = investigate(ctx, store, clients[0], cache=cache, fallback_clients=clients[1:])
        latency = round(time.perf_counter() - t0, 2)
        rule = rule_investigate(InvestigationTools(store, e["meter"], anchor), e["predicted_label"])
        audit_name = f"{e['event_id']}.json"
        model = models.get(llm.provider) if llm.provider else None
        record = (cache.get(cache.key(ctx.episode_key, system_prompt(ctx), model, llm.provider)) or {}) if model else {}
        (SHOWCASE_DIR / audit_name).write_text(json.dumps({
            "event": e, "llm_verdict": llm.to_dict(), "rule_verdict": rule.to_dict(),
            "messages": record.get("messages"), "usage": record.get("usage"),
        }, indent=1, default=str), encoding="utf-8")
        run = {
            "event_id": e["event_id"], "meter": e["meter"], "anchor_ts": e["anchor_ts"],
            "predicted_label": e["predicted_label"], "true_family": e["true_family"], "true_cause": e["true_cause"],
            "is_trap": e["is_trap"], "trap_kind": e["trap_kind"], "cross_family": e["cross_family"],
            "llm": {"cause": llm.cause, "runner_up": llm.runner_up, "suggested_family": llm.suggested_family,
                     "confidence": llm.confidence, "source": llm.source, "provider": llm.provider,
                     "model": model, "validator": llm.validator},
            "rule": {"cause": rule.cause, "runner_up": rule.runner_up, "suggested_family": rule.suggested_family},
            "tool_calls": len(llm.tool_trail), "tool_trail": [t["tool"] for t in llm.tool_trail],
            "latency_s": latency, "audit_file": audit_name,
        }
        runs.append(run)
        print(f"{e['event_id']}: true={e['true_cause']} llm={llm.cause} ({llm.source}) rule={rule.cause} "
              f"tools={run['tool_calls']} {latency}s")
    (SHOWCASE_DIR / "showcase.json").write_text(json.dumps({
        "generated_at": datetime.now(timezone.utc).isoformat(), "models": models, "runs": runs,
        "note": "A demonstration of the investigation end to end; no accuracy is claimed from these runs.",
    }, indent=1, default=str), encoding="utf-8")
    print(f"Wrote {SHOWCASE_DIR / 'showcase.json'}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    main()
