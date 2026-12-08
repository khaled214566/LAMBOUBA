"""
Grid incidents: one alert for one network event
===============================================
A feeder trip makes every meter on the feeder report a power cut; a grid
frequency excursion makes all 200 meters report it. A control room sees one
incident, not one alert per house. This module groups the detector's
grid-type meter alerts into incidents and names each from what SCADA saw at the
feeder head or the substation (breaker open, MV supply lost or out of band, tap
off nominal, feeder current spike).

Only predictions and SCADA tables are read; never labels or the answer key.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

#: Grid-type verdicts and the event family they belong to.
GRID_FAMILY = {"power_cut": "supply", "overvoltage": "voltage", "undervoltage": "voltage",
               "frequency_deviation": "frequency", "dropout": "comms", "missing_data": "comms"}
FALLBACK_LABEL = {"supply": "segment_supply_lost", "voltage": "feeder_voltage_out_of_band",
                  "frequency": "grid_frequency_deviation", "comms": "dcu_comms_loss"}
SEVERITY = {"supply": "HIGH", "voltage": "MEDIUM", "frequency": "MEDIUM", "comms": "INFO"}
TIER1 = {"supply": "GENUINE_GRID_EVENT", "voltage": "GENUINE_GRID_EVENT", "frequency": "GENUINE_GRID_EVENT",
         "comms": "DATA_QUALITY_ISSUE"}

JOIN_MIN = 10          # a meter alert joins a cluster still running (or ended at most this long ago)
MIN_METERS = 3         # fewer meters is a local problem, not a network incident
FREQ_SHARE = 0.20      # a frequency incident needs this share of all meters
MV_NOMINAL_KV = 30.0
MV_BAND_KV = 2.0
CURRENT_SPIKE_A = 50.0


def _ts(x: Any) -> pd.Timestamp:
    t = pd.Timestamp(x)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def _scope(e: Dict[str, Any], meters: Dict[str, Dict[str, Any]]) -> Tuple[str, str]:
    fam = GRID_FAMILY[e["pred_label_25"]]
    info = meters[e["meter_id"]]
    if fam == "frequency":
        return "grid", "ALL"
    if fam == "comms" and info.get("dcu_id"):
        return "dcu", str(info["dcu_id"])
    return "feeder", str(info["feeder_id"])


def _cluster(episodes: Sequence[Dict[str, Any]], meters: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    clusters: List[Dict[str, Any]] = []
    open_: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for e in sorted(episodes, key=lambda x: (x["start"], x["meter_id"])):
        if e["pred_label_25"] not in GRID_FAMILY:
            continue
        kind, sid = _scope(e, meters)
        key = (GRID_FAMILY[e["pred_label_25"]], kind, sid)
        start, end = _ts(e["start"]), _ts(e["end"])
        c = open_.get(key)
        if c is None or start > c["last_end"] + pd.Timedelta(minutes=JOIN_MIN):
            c = {"family": key[0], "kind": kind, "scope": sid, "first": start, "last_end": end, "members": []}
            open_[key] = c
            clusters.append(c)
        c["members"].append(e)
        c["last_end"] = max(c["last_end"], end)
    return clusters


def _merge_substation(clusters: List[Dict[str, Any]], meters: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Feeder clusters of one family that start together on several feeders of a substation are one event."""
    out, used = [], set()
    feeder_clusters = [c for c in clusters if c["kind"] == "feeder"]
    for i, c in enumerate(feeder_clusters):
        if i in used:
            continue
        sub = meters[c["members"][0]["meter_id"]]["substation_id"]
        group = [i]
        for j in range(i + 1, len(feeder_clusters)):
            d = feeder_clusters[j]
            if j in used or d["family"] != c["family"] or d["scope"] == c["scope"]:
                continue
            if meters[d["members"][0]["meter_id"]]["substation_id"] != sub:
                continue
            if abs((d["first"] - c["first"]).total_seconds()) <= 5 * 60:
                group.append(j)
        if len({feeder_clusters[k]["scope"] for k in group}) >= 3:
            used.update(group)
            members = [e for k in group for e in feeder_clusters[k]["members"]]
            out.append({"family": c["family"], "kind": "substation", "scope": str(sub),
                        "first": min(feeder_clusters[k]["first"] for k in group), "members": members})
    out += [c for i, c in enumerate(feeder_clusters) if i not in used]
    out += [c for c in clusters if c["kind"] != "feeder"]
    return out


def _evidence(c: Dict[str, Any], lo: pd.Timestamp, hi: pd.Timestamp, heads: pd.DataFrame,
              subs: pd.DataFrame, sub_feeders: Dict[str, List[str]]) -> Tuple[Optional[str], Optional[pd.Timestamp], str]:
    """(label, first minute SCADA showed it, evidence text) from the head and substation tables."""
    if c["kind"] == "substation":
        s = subs[(subs["substation_id"] == c["scope"]) & (subs["ts"] >= lo) & (subs["ts"] <= hi)]
        dead = s[s["mv_voltage_kV"] <= 0.0]
        if len(dead) >= 2:
            return "substation_supply_lost", dead["ts"].min(), "MV supply 0 kV"
        off = s[(s["mv_voltage_kV"] - MV_NOMINAL_KV).abs() > MV_BAND_KV]
        if len(off) >= 2:
            kv = float(off["mv_voltage_kV"].median())
            return "mv_supply_out_of_band", off["ts"].min(), f"MV supply {kv:.1f} kV"
        feeders = sub_feeders.get(c["scope"], [])
        h = heads[heads["feeder_id"].isin(feeders) & (heads["ts"] >= lo) & (heads["ts"] <= hi)]
        opened = h[h["breaker_state"] == "OPEN"]
        if len(opened) >= 2:
            return "substation_breakers_open", opened["ts"].min(), "feeder breakers OPEN"
        return None, None, ""
    if c["kind"] != "feeder":
        return None, None, ""
    h = heads[(heads["feeder_id"] == c["scope"]) & (heads["ts"] >= lo) & (heads["ts"] <= hi)].sort_values("ts")
    if h.empty:
        return None, None, ""
    opened = h[h["breaker_state"] == "OPEN"]
    if len(opened) >= 2:
        return "feeder_breaker_open", opened["ts"].min(), "feeder breaker OPEN"
    tap = h[h["tap_position"].fillna(0) != 0]
    if len(tap) >= 2:
        pos = int(tap["tap_position"].iloc[0])
        return "feeder_tap_off_nominal", tap["ts"].min(), f"tap at position {pos:+d}"
    base = float(np.nanmedian(h["total_current_A"])) if len(h) else 0.0
    hot = h[h["total_current_A"] > base + CURRENT_SPIKE_A]
    if len(hot) >= 2:
        return "feeder_overload", hot["ts"].min(), f"feeder current {float(hot['total_current_A'].max()):.0f} A"
    return None, None, ""


def grid_incidents(episodes: Sequence[Dict[str, Any]], meters: Dict[str, Dict[str, Any]],
                   heads: pd.DataFrame, subs: pd.DataFrame) -> List[Dict[str, Any]]:
    """Incidents with their grouped meter episodes, sorted by confirmation time.

    ``episodes`` are ``predicted_episodes`` output; ``meters`` maps meter id to its
    feeder, substation and (optionally) DCU. Each returned incident lists its
    member episode ids; members get no alert of their own in the console.
    """
    heads = heads.copy()
    heads["ts"] = pd.to_datetime(heads["ts"], utc=True)
    subs = subs.copy()
    subs["ts"] = pd.to_datetime(subs["ts"], utc=True)
    sub_feeders: Dict[str, List[str]] = {}
    for info in meters.values():
        fs = sub_feeders.setdefault(str(info["substation_id"]), [])
        if info["feeder_id"] not in fs:
            fs.append(info["feeder_id"])

    clusters = _merge_substation(_cluster(episodes, meters), meters)
    out = []
    for c in clusters:
        members = c["members"]
        ids = sorted({e["meter_id"] for e in members})
        need = max(MIN_METERS, int(FREQ_SHARE * len(meters))) if c["family"] == "frequency" else MIN_METERS
        if len(ids) < need:
            continue
        start = min(_ts(e["start"]) for e in members)
        end = max(_ts(e["end"]) for e in members)
        confirms = sorted(_ts(e["confirmed_at"]) for e in members)
        confirmed = confirms[min(MIN_METERS, len(confirms)) - 1]
        label, seen, evidence = _evidence(c, start - pd.Timedelta(minutes=15), end, heads, subs, sub_feeders)
        if seen is not None:
            # SCADA saw it at the head: confirmed after two minutes there, if that is earlier.
            start = min(start, seen)
            confirmed = min(confirmed, seen + pd.Timedelta(minutes=1))
        label = label or FALLBACK_LABEL[c["family"]]
        feeders = sorted({meters[m]["feeder_id"] for m in ids})
        subs_ = sorted({str(meters[m]["substation_id"]) for m in ids})
        out.append({
            "id": f"GRID:{c['scope']}@{start.isoformat()}",
            "kind": "grid", "scope_kind": c["kind"], "scope_id": c["scope"],
            "pred_label_25": label, "pred_label_tier1": TIER1[c["family"]], "severity": SEVERITY[c["family"]],
            "family": c["family"], "evidence": evidence,
            "start": start.isoformat(), "end": end.isoformat(), "confirmed_at": confirmed.isoformat(),
            "duration_min": int((end - start).total_seconds() // 60) + 1,
            "feeder_id": feeders[0] if len(feeders) == 1 else None, "feeder_ids": feeders,
            "substation_id": subs_[0] if len(subs_) == 1 else None,
            "meter_ids": ids, "member_ids": [e["id"] for e in members],
            "confidence": None,
        })
    out.sort(key=lambda x: (x["confirmed_at"], x["id"]))
    return out
