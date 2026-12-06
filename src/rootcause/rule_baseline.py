"""
Rule baseline for root causes
=============================
A hand-written scorer per family that reads the same tools as the LLM. Each
rule adds points to the candidates its evidence supports; the top two are the
answer and runner-up. Evidence quotes tool outputs verbatim, so every number in
it is grounded.

It exists to be beaten (or matched) honestly. It also answers when no LLM key is
set, and it is the LLM's fallback.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from src.data_gen.v5.causes import LABEL_FAMILY, candidates
from src.rootcause.tools import InvestigationTools
from src.rootcause.verdict import FAMILY_LOOKS_WRONG, Verdict


class _Score:
    def __init__(self, family: str):
        self.points: Dict[str, float] = {c.id: 0.0 for c in candidates(family)}
        self.evidence: List[Dict[str, str]] = []
        self.discarded: List[Dict[str, str]] = []

    def add(self, cause: str, pts: float, tool: str, fact: str) -> None:
        self.points[cause] += pts
        self.evidence.append({"tool": tool, "fact": fact})

    def drop(self, source: str, why: str) -> None:
        self.discarded.append({"source": source, "why": why})

    def ranked(self) -> List[Tuple[str, float]]:
        return sorted(self.points.items(), key=lambda kv: (-kv[1], kv[0]))


def _hours_since(ts: Optional[str], anchor: pd.Timestamp) -> Optional[float]:
    if not ts:
        return None
    return (anchor - pd.Timestamp(ts)).total_seconds() / 3600.0


def _recent(records: List[Dict[str, Any]], prefix: str, anchor: pd.Timestamp, hours: float) -> Optional[Dict]:
    hits = [r for r in records if r["action"].startswith(prefix)
            and (h := _hours_since(r["ts"], anchor)) is not None and 0 <= h <= hours]
    return hits[-1] if hits else None


def _family_mismatch(t: InvestigationTools, family: str) -> Optional[Verdict]:
    """The classifier says comms, but the power is off: the family looks wrong."""
    if family != "F5":
        return None
    feeder = t.store.feeder_of(t.meter)
    head = t.call("feeder_head", {"feeder": feeder, "minutes": 30})
    seg = t.call("neighbours", {"meter": t.meter, "scope": "segment", "minutes": 30})
    me = t.call("meter_history", {"meter": t.meter, "days": 1})
    ev: List[Dict[str, str]] = []
    if head.get("breaker_open_minutes", 0) > 0:
        ev.append({"tool": "feeder_head",
                   "fact": f"feeder breaker open for {head['breaker_open_minutes']} min since {head['first_open_ts']}"})
    off = [m for m in seg.get("meters", []) if m["breaker_open_minutes"] >= 3]
    if len(off) >= 1:
        ev.append({"tool": "neighbours",
                   "fact": f"{len(off)} of {len(seg['meters'])} segment neighbours report the supply off "
                           f"({off[0]['meter']}: {off[0]['breaker_open_minutes']} min breaker open)"})
    if not ev:
        return None
    last = me.get("last_60_min", {})
    if last.get("breaker_open_minutes", 0) > 0:
        ev.append({"tool": "meter_history",
                   "fact": f"the meter itself logged {last['breaker_open_minutes']} min with the breaker open"})
    return Verdict(FAMILY_LOOKS_WRONG, None, 0.7, "F4", ev,
                   [{"source": "classifier", "why": "missing readings are explained by the outage, not by comms"}],
                   "The supply is off around this meter, so the missing data is a power cut, not a comms fault.",
                   "rule")


def _f1(t: InvestigationTools, s: _Score) -> None:
    a = t.call("asset", {"meter": t.meter})
    w = t.call("weather", {"hours": 72})
    seg = t.call("neighbours", {"meter": t.meter, "scope": "segment", "minutes": 60})
    peers = t.call("meters_like", {"meter": t.meter, "attribute": "batch", "hours": 96})
    m = t.call("maintenance", {"asset_id": a["batch"], "days": 2})
    h = t.call("meter_history", {"meter": t.meter, "days": 3})
    dead = [n for n in seg.get("meters", []) if n["zero_voltage_minutes"] + n["error_minutes"] > 0]
    storms = [x for x in w.get("storm_hours", []) if 0 <= _hours_since(x, t.anchor) <= 2]
    if storms:
        s.add("surge_damage", 2.0, "weather", f"storm hour at {storms[-1]}")
    if dead:
        s.add("surge_damage", 2.0, "neighbours", f"{len(dead)} segment neighbours also dead or in error")
    else:
        s.add("end_of_life", 0.5, "neighbours", "no segment neighbour is affected")
        s.points["water_ingress"] += 0.3
    push = _recent(m["records"], "firmware update pushed", t.anchor, 24)
    if push:
        s.add("firmware_regression", 3.0, "maintenance", f"{push['action']} at {push['ts']}")
    if peers.get("n_feeders_with_events", 0) >= 2:
        s.add("bad_batch", 2.0, "meters_like",
              f"{peers['n_peers_with_events']} batch {peers['value']} meters with faults on "
              f"{peers['n_feeders_with_events']} feeders in {peers['window_hours']} h")
    if a["age_years"] >= 9:
        s.add("end_of_life", 2.0, "asset", f"meter is {a['age_years']} years old")
    else:
        s.points["bad_batch"] += 0.3
    if a["location"] == "outdoor":
        s.add("water_ingress", 1.0, "asset", "meter is in an outdoor cabinet")
    if w.get("heavy_rain_hours", 0) > 0:
        s.add("water_ingress", 1.5, "weather", f"{w['heavy_rain_hours']} heavy-rain hours in the last 72 h")
    errs = sum(d["error_minutes"] + d["warning_minutes"] for d in h.get("days", [])[:-1])
    if errs >= 5:
        s.add("end_of_life", 0.5, "meter_history", f"{errs} warning/error minutes on the previous days")
        s.points["water_ingress"] += 0.5


def _f2(t: InvestigationTools, s: _Score) -> None:
    a = t.call("asset", {"meter": t.meter})
    w = t.call("weather", {"hours": 6})
    m = t.call("maintenance", {"asset_id": t.meter, "days": 10})
    h = t.call("meter_history", {"meter": t.meter, "days": 2})
    peers = t.call("meters_like", {"meter": t.meter, "attribute": "batch", "hours": 24})
    hot = w.get("last_hours", [{}])[-1].get("temp_C") if w.get("last_hours") else None
    if hot is not None and hot >= 30:
        s.add("heat_stress", 2.0, "weather", f"{hot} °C at the anchor hour")
    swap = _recent(m["records"], "meter replaced", t.anchor, 7 * 24)
    if swap:
        s.add("bad_calibration_after_swap", 3.0, "maintenance", f"meter replaced at {swap['ts']}")
    visit = _recent(m["records"], "terminal tightened", t.anchor, 7 * 24) or \
        _recent(m["records"], "inspection visit", t.anchor, 7 * 24)
    if visit:
        s.add("loose_terminal", 2.0, "maintenance", f"{visit['action']} at {visit['ts']}")
    nr = h.get("days", [{}])[-1].get("neutral_ratio_median") if h.get("days") else None
    if nr is not None and nr < 0.9:
        s.add("loose_terminal", 1.0, "meter_history", f"neutral/phase ratio today {nr}")
    if peers.get("n_peers_kwh_shift_3h", 0) >= 2:
        s.add("batch_calibration", 1.5, "meters_like",
              f"{peers['n_peers_kwh_shift_3h']} batch peers off their usual consumption")
        s.points["heat_stress"] += 0.5
    if a["age_years"] >= 7:
        s.add("sensor_ageing", 1.5 + (0.5 if a["age_years"] >= 9 else 0.0), "asset",
              f"meter is {a['age_years']} years old")


def _f3(t: InvestigationTools, s: _Score, label: str) -> None:
    reg = t.store.registry.loc[t.meter]
    sub = t.call("substation", {"substation_id": reg["substation_id"], "minutes": 30})
    others = t.call("other_feeders", {"minutes": 30, "substation": reg["substation_id"]})
    head = t.call("feeder_head", {"feeder": reg["feeder_id"], "minutes": 30})
    seg = t.call("neighbours", {"meter": t.meter, "scope": "segment", "minutes": 30})
    m = t.call("maintenance", {"asset_id": reg["feeder_id"], "days": 1})
    if sub.get("mv_kv_mean") is not None and abs(sub["mv_kv_mean"] - 30.0) > 2.0:
        s.add("upstream_supply", 3.0, "substation", f"MV supply at {sub['mv_kv_mean']} kV (nominal 30.0)")
    hit = [f for f in others.get("feeders", []) if f["over"] + f["under"] > 0]
    if len(hit) >= 4:
        s.add("upstream_supply", 1.0, "other_feeders", f"{len(hit)} feeders of the substation out of band")
    tap = _recent(m["records"], "tap changed to position", t.anchor, 2)
    if tap and not tap["action"].endswith(" 0"):
        s.add("tap_misset", 3.0, "maintenance", f"{tap['action']} at {tap['ts']}")
    elif any(p != 0 for p in head.get("tap_positions", [])):
        s.add("tap_misset", 1.0, "feeder_head", f"tap positions {head['tap_positions']}")
    hour = t.anchor.hour
    labels = {"over": sum(n["over_v_minutes"] > 0 for n in seg.get("meters", [])),
              "under": sum(n["under_v_minutes"] > 0 for n in seg.get("meters", []))}
    if labels["over"] and labels["under"]:
        s.add("floating_neutral", 3.0, "neighbours",
              f"{labels['over']} segment neighbours high and {labels['under']} low at the same time")
    if label == "undervoltage" and (17 <= hour < 22):
        s.add("feeder_overload", 1.0, "feeder_head", f"evening peak, feeder current up to {head.get('current_max_A')} A")
    if label == "undervoltage" and head.get("head_v_mean") is not None and head["head_v_mean"] < 229:
        s.add("feeder_overload", 0.5, "feeder_head", f"head voltage {head['head_v_mean']} V")
    if label == "overvoltage" and hour < 5:
        s.add("light_load_night", 1.5, "feeder_head", f"night, head voltage up to {head.get('head_v_max')} V")
    if label == "overvoltage" and head.get("head_v_mean") is not None and head["head_v_mean"] > 233:
        s.add("light_load_night", 1.0, "feeder_head", f"head voltage {head['head_v_mean']} V")


def _f4(t: InvestigationTools, s: _Score) -> None:
    reg = t.store.registry.loc[t.meter]
    sub = t.call("substation", {"substation_id": reg["substation_id"], "minutes": 30})
    head = t.call("feeder_head", {"feeder": reg["feeder_id"], "minutes": 30})
    seg = t.call("neighbours", {"meter": t.meter, "scope": "segment", "minutes": 30})
    mf = t.call("maintenance", {"asset_id": reg["feeder_id"], "days": 4})
    mm = t.call("maintenance", {"asset_id": t.meter, "days": 2})
    if sub.get("zero_kw_minutes", 0) > 0:
        s.add("substation_outage", 3.0, "substation", f"substation delivered 0 kW for {sub['zero_kw_minutes']} min")
    if head.get("breaker_open_minutes", 0) > 0:
        plan = _recent(mf["records"], "planned outage", t.anchor, 96)
        if plan:
            s.add("planned_outage", 3.0, "maintenance", f"{plan['action']} announced at {plan['ts']}")
        s.add("feeder_breaker_trip", 2.0, "feeder_head", f"feeder breaker open for {head['breaker_open_minutes']} min")
        if head.get("current_max_A") and head.get("current_mean_A") and head["current_max_A"] > 2 * max(
                head["current_mean_A"], 1):
            s.add("feeder_breaker_trip", 0.5, "feeder_head", f"current peak {head['current_max_A']} A")
    else:
        off = [n for n in seg.get("meters", []) if n["breaker_open_minutes"] > 0 or n["zero_voltage_minutes"] > 0]
        if off:
            s.add("cable_fault", 2.0, "neighbours", f"{len(off)} segment neighbours without supply, feeder breaker closed")
        else:
            s.add("customer_disconnection", 1.0, "neighbours", "no segment neighbour is affected")
    disc = _recent(mm["records"], "customer disconnected", t.anchor, 6)
    if disc:
        s.add("customer_disconnection", 3.0, "maintenance", f"{disc['action']} at {disc['ts']}")


def _f5(t: InvestigationTools, s: _Score) -> None:
    reg = t.store.registry.loc[t.meter]
    a = t.call("asset", {"meter": t.meter})
    feed = t.call("neighbours", {"meter": t.meter, "scope": "feeder", "minutes": 30})
    me = t.call("meter_history", {"meter": t.meter, "days": 1})
    if isinstance(reg["dcu_id"], str):
        d = t.call("dcu", {"dcu_id": reg["dcu_id"], "hours": 2})
        downs = [e for e in d.get("events", []) if e["event"] == "link_down"]
        if downs:
            s.add("dcu_failure", 3.0, "dcu", f"DCU {d['dcu']} link down at {downs[-1]['ts']}")
        if d.get("members_silent_last_15min", 0) >= max(2, d.get("n_members", 0) // 2):
            s.add("dcu_failure", 1.5, "dcu", f"{d['members_silent_last_15min']} of {d['n_members']} DCU meters silent")
        bursts = [e for e in d.get("events", []) if e["event"] == "packet_loss_burst"]
        if bursts:
            s.add("plc_noise", 1.0, "dcu", f"{len(bursts)} packet-loss bursts on DCU {d['dcu']}")
    if a["comm"] == "Cellular-4G":
        s.add("gprs_outage", 1.0, "asset", "meter reports over the cellular network")
        if feed.get("n_missing", 0) >= 2:
            s.add("gprs_outage", 1.5, "neighbours", f"{feed['n_missing']} feeder neighbours silent")
    elif a["comm"] == "G3-PLC":
        last = me.get("last_60_min", {})
        if 0 < last.get("missing_minutes", 0) < 48:
            s.add("plc_noise", 1.0, "meter_history", f"{last['missing_minutes']} of 60 minutes missing (intermittent)")
        if 17 <= t.anchor.hour < 22:
            s.points["plc_noise"] += 0.5
    if feed.get("n_missing", 0) + feed.get("n_zero_voltage", 0) == 0:
        s.add("comms_module_fault", 1.5, "neighbours", "no feeder neighbour is silent")
    if a["age_years"] >= 9:
        s.add("comms_module_fault", 0.5, "asset", f"meter is {a['age_years']} years old")


def _f6(t: InvestigationTools, s: _Score) -> None:
    seg = t.call("neighbours", {"meter": t.meter, "scope": "segment", "minutes": 60})
    me = t.call("meter_history", {"meter": t.meter, "days": 7})
    c = t.call("customer", {"meter": t.meter})
    peers = t.call("meters_like", {"meter": t.meter, "attribute": "batch", "hours": 168})
    flagged = [n for n in seg.get("meters", []) if n["magnetic_flag_minutes"] > 0]
    if flagged:
        s.add("external_field_false_alarm", 2.0, "neighbours", f"{len(flagged)} segment neighbours also flag a magnet")
    pct = me.get("last_60_min", {}).get("kwh_vs_own_history_pct")
    if pct is not None and pct <= -30:
        s.add("genuine_magnet_fraud", 1.5, "meter_history", f"consumption {pct} % against its own history")
        s.points["repeat_offender"] += 0.5
    elif pct is not None:
        s.add("external_field_false_alarm", 1.0, "meter_history", f"consumption {pct} % against its own history")
        s.points["device_sensor_glitch"] += 1.0
    if c.get("prior_fraud_cases", 0) >= 1:
        s.add("repeat_offender", 2.0, "customer", f"{c['prior_fraud_cases']} earlier fraud case on record")
    if c.get("occupant_change_date"):
        s.add("genuine_magnet_fraud", 0.5, "customer", f"new occupant since {c['occupant_change_date']}")
    mag_peers = [p for p in peers.get("peers_with_events", []) if p["magnetic_flag_minutes"] > 0]
    if mag_peers:
        s.add("device_sensor_glitch", 1.5, "meters_like",
              f"{len(mag_peers)} batch {peers['value']} meters flagged a magnet in the last week")


def rule_investigate(tools: InvestigationTools, predicted_label: str) -> Verdict:
    if predicted_label not in LABEL_FAMILY:
        raise ValueError(f"no root-cause candidates for class {predicted_label!r}")
    t0 = time.perf_counter()
    family = LABEL_FAMILY[predicted_label]
    mismatch = _family_mismatch(tools, family)
    if mismatch is not None:
        mismatch.tool_trail = list(tools.trail)
        mismatch.latency_s = round(time.perf_counter() - t0, 3)
        return mismatch
    s = _Score(family)
    {"F1": lambda: _f1(tools, s), "F2": lambda: _f2(tools, s), "F3": lambda: _f3(tools, s, predicted_label),
     "F4": lambda: _f4(tools, s), "F5": lambda: _f5(tools, s), "F6": lambda: _f6(tools, s)}[family]()
    ranked = s.ranked()
    (top, p1), (second, p2) = ranked[0], ranked[1]
    total = sum(max(0.0, p) for _, p in ranked)
    conf = 0.2 if total <= 0 else min(0.95, max(0.2, p1 / total))
    for cause, pts in ranked[2:]:
        if pts == 0:
            s.drop(cause, "no supporting evidence found")
    if not s.evidence:
        s.evidence.append({"tool": "rule", "fact": "no source gave a distinguishing clue"})
    return Verdict(
        cause=top, runner_up=second if p2 > 0 else None, confidence=round(conf, 2), suggested_family=None,
        evidence=s.evidence, discarded=s.discarded,
        explanation=f"Rule baseline: the evidence supports {top} most, then {second}.",
        source="rule", tool_trail=list(tools.trail), latency_s=round(time.perf_counter() - t0, 3),
    )
