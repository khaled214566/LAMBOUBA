"""
Read-only investigation tools over the v5 data sources
======================================================
Each tool returns a compact, JSON-serialisable summary (counts, min/mean/max,
short lists), never raw minute dumps, so a whole investigation fits a free-tier
token budget. Every tool is bounded in time: nothing after the anchor (the minute
being investigated) is ever visible.

A bad argument (an unknown meter, an unknown scope) returns ``{"error": ...}``
instead of raising, so a language model can read the error and carry on.
"""

from __future__ import annotations

import inspect
import json
import math
from typing import Any, Callable, Dict, List, Optional

import numpy as np
import pandas as pd

from src.rootcause.store import V5Store, finite

OVER_V = 255.0
UNDER_V = 204.5
POWERED_V = 50.0


def _r(x: Any, nd: int = 1) -> Optional[float]:
    v = finite(x)
    return None if v is None else round(v, nd)


def _iso(ts: pd.Timestamp) -> str:
    return pd.Timestamp(ts).tz_convert("UTC").isoformat()


def meter_window_summary(df: pd.DataFrame, history: Optional[pd.DataFrame] = None) -> Dict[str, Any]:
    """Summary of one meter's rows in a window, optionally against the same clock minutes on earlier days."""
    n = len(df)
    v = df["voltage_V"].to_numpy(dtype=float) if n else np.array([])
    powered = v[np.isfinite(v) & (v > POWERED_V)]
    kwh_series = df["active_import_kWh"].to_numpy(dtype=float) if n else np.array([])
    kwh = float(kwh_series[-1] - kwh_series[0]) if n > 1 else 0.0
    diag = df["auto_diagnostic"].to_numpy() if n else np.array([])
    out: Dict[str, Any] = {
        "minutes": int(n),
        "missing_minutes": int(np.isnan(v).sum()),
        "zero_voltage_minutes": int((v == 0).sum()),
        "over_v_minutes": int((powered > OVER_V).sum()),
        "under_v_minutes": int((powered < UNDER_V).sum()),
        "v_min": _r(powered.min()) if len(powered) else None,
        "v_mean": _r(powered.mean()) if len(powered) else None,
        "v_max": _r(powered.max()) if len(powered) else None,
        "error_minutes": int((diag == "ERROR").sum()),
        "warning_minutes": int((diag == "WARNING").sum()),
        "magnetic_flag_minutes": int(df["magnetic_field_detected"].sum()) if n else 0,
        "cover_flag_minutes": int((df["top_cover_opened"] | df["terminal_cover_opened"]).sum()) if n else 0,
        "breaker_open_minutes": int((df["breaker_state"] == "OPEN").sum()) if n else 0,
        "kwh": round(kwh, 2),
    }
    if n > 1:
        kw = np.diff(kwh_series) * 60.0
        i_n = df["neutral_current_A"].to_numpy(dtype=float)[1:]
        vv = v[1:]
        ok = np.isfinite(i_n) & np.isfinite(vv) & (vv > POWERED_V) & (kw > 0.05)
        out["neutral_ratio_median"] = _r(np.median(i_n[ok] / (kw[ok] * 1000.0 / vv[ok])), 2) if ok.any() else None
    else:
        out["neutral_ratio_median"] = None
    if history is not None:
        hist_minutes = len(history)
        out["history_minutes"] = int(hist_minutes)
        if hist_minutes > 1 and n > 1:
            h = history["active_import_kWh"].to_numpy(dtype=float)
            day = history.index.normalize()
            per_day = [float(h[day == d][-1] - h[day == d][0]) for d in np.unique(day) if (day == d).sum() > 1]
            base = float(np.mean(per_day)) * (n / max(1, hist_minutes / max(1, len(per_day)))) if per_day else 0.0
            out["kwh_vs_own_history_pct"] = _r((kwh / base - 1.0) * 100.0, 0) if base > 0.01 else None
        else:
            out["kwh_vs_own_history_pct"] = None
    return out


def _brief(s: Dict[str, Any]) -> Dict[str, Any]:
    keep = ("minutes", "missing_minutes", "zero_voltage_minutes", "over_v_minutes", "under_v_minutes", "v_min",
            "v_max", "error_minutes", "magnetic_flag_minutes", "breaker_open_minutes", "kwh_vs_own_history_pct")
    return {k: s[k] for k in keep if k in s}


def _abnormality(s: Dict[str, Any]) -> float:
    return (s["missing_minutes"] + s["zero_voltage_minutes"] + s["over_v_minutes"] + s["under_v_minutes"]
            + s["error_minutes"] + s["magnetic_flag_minutes"] + s["breaker_open_minutes"])


class InvestigationTools:
    def __init__(self, store: V5Store, meter: str, anchor: pd.Timestamp, report: Optional[dict] = None):
        self.store = store
        self.meter = meter
        self.anchor = pd.Timestamp(anchor).tz_convert("UTC") if pd.Timestamp(anchor).tzinfo else \
            pd.Timestamp(anchor).tz_localize("UTC")
        self._report = report
        self.trail: List[Dict[str, Any]] = []

    # ── helpers ──────────────────────────────────────────────────────────────
    def _bad_meter(self, meter: str) -> Optional[Dict[str, str]]:
        return None if self.store.has_meter(meter) else {"error": f"unknown meter {meter!r}"}

    def _window(self, minutes: int) -> pd.Timestamp:
        minutes = int(min(max(int(minutes), 5), 1440))
        return self.anchor - pd.Timedelta(minutes=minutes - 1)

    def _rows(self, meter: str, start: pd.Timestamp, end: Optional[pd.Timestamp] = None) -> pd.DataFrame:
        end = self.anchor if end is None else min(end, self.anchor)
        df = self.store.telemetry(meter)
        return df.loc[start:end]

    def _summary(self, meter: str, minutes: int, with_history: bool = True) -> Dict[str, Any]:
        lo = self._window(minutes)
        win = self._rows(meter, lo)
        hist = None
        if with_history:
            parts = []
            for d in range(1, 8):
                a, b = lo - pd.Timedelta(days=d), self.anchor - pd.Timedelta(days=d)
                parts.append(self._rows(meter, a, b))
            hist = pd.concat(parts) if parts else None
        return meter_window_summary(win, hist)

    # ── tools ────────────────────────────────────────────────────────────────
    def report(self) -> Dict[str, Any]:
        """The classifier's verdict and the deterministic technician report for this episode."""
        if not self._report:
            return {"error": "no report was provided for this case"}
        return self._report

    def meter_history(self, meter: str, days: int = 7) -> Dict[str, Any]:
        """Day-by-day summary of one meter up to the anchor, plus its last hour."""
        bad = self._bad_meter(meter)
        if bad:
            return bad
        days = int(min(max(int(days), 1), 14))
        lo = self.anchor - pd.Timedelta(days=days)
        rows = self._rows(meter, lo)
        out_days = []
        for d, g in rows.groupby(rows.index.normalize()):
            s = meter_window_summary(g)
            out_days.append({"day": str(d.date()), "kwh": s["kwh"], "error_minutes": s["error_minutes"],
                             "warning_minutes": s["warning_minutes"], "missing_minutes": s["missing_minutes"],
                             "zero_voltage_minutes": s["zero_voltage_minutes"],
                             "magnetic_flag_minutes": s["magnetic_flag_minutes"],
                             "neutral_ratio_median": s["neutral_ratio_median"]})
        return {
            "meter": meter,
            "history_minutes": int(len(rows)),
            "first_ts": _iso(rows.index[0]) if len(rows) else None,
            "last_ts": _iso(rows.index[-1]) if len(rows) else None,
            "days": out_days,
            "last_60_min": _brief(self._summary(meter, 60)),
        }

    def neighbours(self, meter: str, scope: str = "segment", minutes: int = 60) -> Dict[str, Any]:
        """Other meters on the same cable segment, or a summary of the whole feeder."""
        bad = self._bad_meter(meter)
        if bad:
            return bad
        if scope not in ("segment", "feeder"):
            return {"error": f"scope must be 'segment' or 'feeder', not {scope!r}"}
        reg = self.store.registry
        me = reg.loc[meter]
        if scope == "segment":
            peers = reg[reg["segment_id"] == me["segment_id"]].index.drop(meter)
            items = []
            for p in peers:
                s = self._summary(p, minutes)
                items.append({"meter": p, "distance_m": _r(reg.at[p, "distance_from_transformer_m"], 0),
                              "comm": reg.at[p, "comm_channel"], **_brief(s)})
            return {"scope": "segment", "segment": me["segment_id"], "window_min": int(minutes),
                    "meters": items}
        peers = reg[reg["feeder_id"] == me["feeder_id"]].index.drop(meter)
        sums = {p: self._summary(p, minutes, with_history=False) for p in peers}
        counts = {
            "n_meters": len(peers),
            "n_zero_voltage": sum(s["zero_voltage_minutes"] > s["minutes"] / 2 for s in sums.values()),
            "n_missing": sum(s["missing_minutes"] > s["minutes"] / 4 for s in sums.values()),
            "n_over_v": sum(s["over_v_minutes"] > 0 for s in sums.values()),
            "n_under_v": sum(s["under_v_minutes"] > 0 for s in sums.values()),
            "n_errors": sum(s["error_minutes"] > 0 for s in sums.values()),
            "n_magnetic_flag": sum(s["magnetic_flag_minutes"] > 0 for s in sums.values()),
        }
        top = sorted(sums, key=lambda p: (-_abnormality(sums[p]), p))[:5]
        return {"scope": "feeder", "feeder": me["feeder_id"], "window_min": int(minutes), **counts,
                "most_abnormal": [{"meter": p, "segment": reg.at[p, "segment_id"],
                                   "distance_m": _r(reg.at[p, "distance_from_transformer_m"], 0),
                                   "comm": reg.at[p, "comm_channel"],
                                   **{k: v for k, v in _brief(sums[p]).items() if v}} for p in top
                                  if _abnormality(sums[p]) > 0]}

    def _head_frame(self, feeder: str, lo: pd.Timestamp, hi: pd.Timestamp) -> pd.DataFrame:
        h = self.store.feeder_head
        return h[(h["feeder_id"] == feeder) & (h["ts"] >= lo) & (h["ts"] <= hi)]

    def feeder_head(self, feeder: str, minutes: int = 60) -> Dict[str, Any]:
        """Measurements at the feeder's departure in the substation."""
        if feeder not in set(self.store.registry["feeder_id"]):
            return {"error": f"unknown feeder {feeder!r}"}
        lo = self._window(minutes)
        h = self._head_frame(feeder, lo, self.anchor)
        prev = self._head_frame(feeder, lo - pd.Timedelta(hours=1), lo - pd.Timedelta(minutes=1))
        if h.empty:
            return {"feeder": feeder, "window_min": int(minutes), "minutes": 0}
        open_ = h["breaker_state"] == "OPEN"
        return {
            "feeder": feeder, "window_min": int(minutes), "window_end": _iso(h["ts"].iloc[-1]),
            "head_v_min": _r(h["head_voltage_V"].min()), "head_v_mean": _r(h["head_voltage_V"].mean()),
            "head_v_max": _r(h["head_voltage_V"].max()),
            "current_mean_A": _r(h["total_current_A"].mean()), "current_max_A": _r(h["total_current_A"].max()),
            "delivered_kw_mean": _r(h["delivered_kW"].mean()), "delivered_kw_min": _r(h["delivered_kW"].min()),
            "delivered_kw_prev_hour_mean": _r(prev["delivered_kW"].mean()) if len(prev) else None,
            "breaker_open_minutes": int(open_.sum()),
            "first_open_ts": _iso(h.loc[open_, "ts"].iloc[0]) if open_.any() else None,
            "tap_positions": sorted({int(x) for x in h["tap_position"]}),
        }

    def other_feeders(self, minutes: int = 60, substation: Optional[str] = None) -> Dict[str, Any]:
        """Every feeder's head readings and meter counts at the same time (all, or one substation's)."""
        reg = self.store.registry
        if substation is not None and substation not in set(reg["substation_id"]):
            return {"error": f"unknown substation {substation!r}"}
        feeders = sorted(set(reg["feeder_id"] if substation is None else reg.loc[reg["substation_id"] == substation,
                                                                                    "feeder_id"]))
        lo = self._window(minutes)
        h = self.store.feeder_head
        h = h[(h["ts"] >= lo) & (h["ts"] <= self.anchor)]
        rows = []
        for f in feeders:
            g = h[h["feeder_id"] == f]
            ms = reg[reg["feeder_id"] == f].index
            sums = [meter_window_summary(self._rows(m, lo)) for m in ms]
            rows.append({
                "feeder": f, "substation": reg.loc[ms[0], "substation_id"],
                "breaker_open_min": int((g["breaker_state"] == "OPEN").sum()),
                "head_v_mean": _r(g["head_voltage_V"].mean()), "kw_mean": _r(g["delivered_kW"].mean(), 0),
                "dead": sum(s["zero_voltage_minutes"] > s["minutes"] / 2 for s in sums),
                "silent": sum(s["missing_minutes"] > s["minutes"] / 4 for s in sums),
                "over": sum(s["over_v_minutes"] > 0 for s in sums),
                "under": sum(s["under_v_minutes"] > 0 for s in sums),
            })
        return {"window_min": int(minutes), "feeders": rows}

    def substation(self, substation_id: str, minutes: int = 60) -> Dict[str, Any]:
        """Medium-voltage side of a substation."""
        s = self.store.substation
        if substation_id not in set(s["substation_id"]):
            return {"error": f"unknown substation {substation_id!r}"}
        lo = self._window(minutes)
        g = s[(s["substation_id"] == substation_id) & (s["ts"] >= lo) & (s["ts"] <= self.anchor)]
        prev = s[(s["substation_id"] == substation_id) & (s["ts"] >= lo - pd.Timedelta(hours=1)) & (s["ts"] < lo)]
        if g.empty:
            return {"substation": substation_id, "minutes": 0}
        return {
            "substation": substation_id, "window_min": int(minutes),
            "feeders": sorted(set(self.store.registry.loc[self.store.registry["substation_id"] == substation_id,
                                                          "feeder_id"])),
            "mv_kv_min": _r(g["mv_voltage_kV"].min(), 2), "mv_kv_mean": _r(g["mv_voltage_kV"].mean(), 2),
            "mv_kv_max": _r(g["mv_voltage_kV"].max(), 2), "mv_nominal_kv": 30.0,
            "total_kw_mean": _r(g["total_kW"].mean(), 0), "zero_kw_minutes": int((g["total_kW"] <= 0).sum()),
            "total_kw_prev_hour_mean": _r(prev["total_kW"].mean(), 0) if len(prev) else None,
            "tap_positions": sorted({int(x) for x in g["tap_position"]}),
        }

    def asset(self, meter: str) -> Dict[str, Any]:
        """Asset record: model, batch, firmware, install date and age, location, network position."""
        bad = self._bad_meter(meter)
        if bad:
            return bad
        a = self.store.assets.loc[meter]
        reg = self.store.registry.loc[meter]
        age = (self.anchor.tz_localize(None) - pd.Timestamp(a["install_date"])).days / 365.25
        return {"meter": meter, "model": a["model"], "batch": a["batch_id"], "firmware": a["firmware"],
                "install_date": a["install_date"], "age_years": round(age, 1), "location": a["location"],
                "comm": reg["comm_channel"], "dcu": reg["dcu_id"] if isinstance(reg["dcu_id"], str) else None,
                "segment": reg["segment_id"],
                "feeder": reg["feeder_id"], "substation": reg["substation_id"],
                "distance_m": _r(reg["distance_from_transformer_m"], 0)}

    def meters_like(self, meter: str, attribute: str = "batch", hours: int = 72) -> Dict[str, Any]:
        """Meters sharing this meter's batch, firmware or model, and what they showed recently."""
        bad = self._bad_meter(meter)
        if bad:
            return bad
        col = {"batch": "batch_id", "firmware": "firmware", "model": "model"}.get(attribute)
        if col is None:
            return {"error": f"attribute must be batch, firmware or model, not {attribute!r}"}
        hours = int(min(max(int(hours), 1), 336))
        a = self.store.assets
        value = a.at[meter, col]
        peers = [m for m in a.index[a[col] == value] if m != meter]
        lo = self.anchor - pd.Timedelta(hours=hours)
        reg = self.store.registry
        events = []
        for p in peers:
            s = meter_window_summary(self._rows(p, lo))
            dead = s["zero_voltage_minutes"] - s["breaker_open_minutes"]
            if s["error_minutes"] or dead > 0 or s["magnetic_flag_minutes"]:
                events.append({"meter": p, "feeder": reg.at[p, "feeder_id"], "error_minutes": s["error_minutes"],
                               "dead_minutes": int(max(0, dead)), "magnetic_flag_minutes": s["magnetic_flag_minutes"]})
        events.sort(key=lambda e: (-(e["dead_minutes"] + e["error_minutes"] + e["magnetic_flag_minutes"]), e["meter"]))
        # Consumption of each peer over the last 3 hours against its own same-hours history.
        shifts = [self._summary(p, 180).get("kwh_vs_own_history_pct") for p in peers]
        shifts = [x for x in shifts if x is not None]
        return {"attribute": attribute, "value": value, "window_hours": hours, "n_peers": len(peers),
                "n_peers_kwh_shift_3h": sum(abs(x) >= 20 for x in shifts),
                "peers_kwh_shift_3h_median_pct": _r(np.median(shifts), 0) if shifts else None,
                "n_peer_feeders": len({reg.at[p, "feeder_id"] for p in peers}),
                "n_peers_with_events": len(events),
                "n_feeders_with_events": len({e["feeder"] for e in events}), "peers_with_events": events[:6]}

    def customer(self, meter: str) -> Dict[str, Any]:
        """Customer record: contract, occupant change, earlier fraud cases."""
        bad = self._bad_meter(meter)
        if bad:
            return bad
        c = self.store.customers.loc[meter]
        occ = c["occupant_change_date"]
        return {"meter": meter, "contract": c["contract"],
                "occupant_change_date": None if occ is None or occ != occ else occ,
                "prior_fraud_cases": int(c["prior_fraud_cases"])}

    def maintenance(self, asset_id: str, days: int = 14) -> Dict[str, Any]:
        """Maintenance log entries for a meter, feeder, substation, batch or DCU id."""
        days = int(min(max(int(days), 1), 30))
        m = self.store.maintenance
        lo = self.anchor - pd.Timedelta(days=days)
        rows = m[(m["asset_id"] == asset_id) & (m["ts"] <= self.anchor) & (m["ts"] >= lo)]
        recs = [{"ts": _iso(r.ts), "asset_kind": r.asset_kind, "action": r.action} for r in rows.itertuples()]
        return {"asset_id": asset_id, "days": days, "n_records": len(recs), "records": recs[-20:]}

    def dcu(self, dcu_id: str, hours: int = 24) -> Dict[str, Any]:
        """Data-concentrator log and the current status of the meters it relays."""
        if dcu_id not in set(self.store.registry["dcu_id"].dropna()):
            return {"error": f"unknown DCU {dcu_id!r}"}
        hours = int(min(max(int(hours), 1), 168))
        lo = self.anchor - pd.Timedelta(hours=hours)
        log = self.store.dcu_log
        rows = log[(log["dcu_id"] == dcu_id) & (log["ts"] >= lo) & (log["ts"] <= self.anchor)]
        reg = self.store.registry
        members = reg.index[reg["dcu_id"] == dcu_id]
        now = [meter_window_summary(self._rows(m, self._window(15))) for m in members]
        return {"dcu": dcu_id, "window_hours": hours, "n_members": len(members),
                "member_feeders": sorted(set(reg.loc[members, "feeder_id"])),
                "members_silent_last_15min": sum(s["missing_minutes"] + s["zero_voltage_minutes"] > 7 for s in now),
                "events": [{"ts": _iso(r.ts), "event": r.event, "value": _r(r.value)}
                           for r in rows.itertuples()][-15:]}

    def weather(self, hours: int = 48) -> Dict[str, Any]:
        """Sfax weather over the last hours: temperature, rain, storms."""
        hours = int(min(max(int(hours), 1), 168))
        w = self.store.weather
        g = w[(w["hour_ts"] <= self.anchor) & (w["hour_ts"] > self.anchor - pd.Timedelta(hours=hours))]
        if g.empty:
            return {"window_hours": hours, "hours": 0, "last_hours": []}
        return {
            "window_hours": hours, "hours": int(len(g)),
            "temp_max_C": _r(g["temp_C"].max()), "hours_at_or_above_30C": int((g["temp_C"] >= 30).sum()),
            "rain_total_mm": _r(g["rain_mm"].sum()), "heavy_rain_hours": int((g["rain_mm"] >= 4.0).sum()),
            "storm_hours": [_iso(t) for t in g.loc[g["storm"], "hour_ts"]][-8:],
            "last_hours": [{"hour": _iso(r.hour_ts), "temp_C": _r(r.temp_C), "rain_mm": _r(r.rain_mm),
                            "storm": bool(r.storm)} for r in g.tail(4).itertuples()],
        }

    # ── dispatch ─────────────────────────────────────────────────────────────
    def call(self, name: str, args: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        args = dict(args or {})
        fn: Optional[Callable[..., Dict[str, Any]]] = getattr(self, name, None) if name in TOOL_NAMES else None
        if fn is None:
            out: Dict[str, Any] = {"error": f"unknown tool {name!r}"}
        else:
            try:
                inspect.signature(fn).bind(**args)
                out = fn(**args)
            except (TypeError, ValueError) as exc:
                out = {"error": f"bad arguments for {name}: {exc}"}
            except KeyError as exc:
                out = {"error": f"not found: {exc}"}
            except Exception as exc:  # noqa: BLE001 - a tool must never break the investigation
                out = {"error": f"bad arguments for {name}: {type(exc).__name__}"}
        out = _no_nan(json.loads(json.dumps(out, default=str)))
        self.trail.append({"tool": name, "args": args, "output": out})
        return out


def _no_nan(x: Any) -> Any:
    """NaN / inf are not JSON; the browser's parser rejects them. Replace them with null."""
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, dict):
        return {k: _no_nan(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_no_nan(v) for v in x]
    return x


def _schema(name: str, description: str, props: Dict[str, Any], required: List[str]) -> Dict[str, Any]:
    return {"type": "function", "function": {"name": name, "description": description,
                                             "parameters": {"type": "object", "properties": props,
                                                            "required": required}}}


_M = {"type": "string", "description": "meter id, e.g. MS212-TN-0005"}
TOOL_SCHEMAS: List[Dict[str, Any]] = [
    _schema("report", InvestigationTools.report.__doc__, {}, []),
    _schema("meter_history", InvestigationTools.meter_history.__doc__,
            {"meter": _M, "days": {"type": "integer", "minimum": 1, "maximum": 14}}, ["meter"]),
    _schema("neighbours", InvestigationTools.neighbours.__doc__,
            {"meter": _M, "scope": {"type": "string", "enum": ["segment", "feeder"]},
             "minutes": {"type": "integer", "minimum": 5, "maximum": 1440}}, ["meter"]),
    _schema("feeder_head", InvestigationTools.feeder_head.__doc__,
            {"feeder": {"type": "string"}, "minutes": {"type": "integer", "minimum": 5, "maximum": 1440}}, ["feeder"]),
    _schema("other_feeders", InvestigationTools.other_feeders.__doc__,
            {"minutes": {"type": "integer", "minimum": 5, "maximum": 1440},
             "substation": {"type": "string", "description": "S1 or S2; omit for all feeders"}}, []),
    _schema("substation", InvestigationTools.substation.__doc__,
            {"substation_id": {"type": "string"}, "minutes": {"type": "integer", "minimum": 5, "maximum": 1440}},
            ["substation_id"]),
    _schema("asset", InvestigationTools.asset.__doc__, {"meter": _M}, ["meter"]),
    _schema("meters_like", InvestigationTools.meters_like.__doc__,
            {"meter": _M, "attribute": {"type": "string", "enum": ["batch", "firmware", "model"]},
             "hours": {"type": "integer", "minimum": 1, "maximum": 336}}, ["meter", "attribute"]),
    _schema("customer", InvestigationTools.customer.__doc__, {"meter": _M}, ["meter"]),
    _schema("maintenance", InvestigationTools.maintenance.__doc__,
            {"asset_id": {"type": "string", "description": "meter, feeder, substation, batch or DCU id"},
             "days": {"type": "integer", "minimum": 1, "maximum": 30}}, ["asset_id"]),
    _schema("dcu", InvestigationTools.dcu.__doc__,
            {"dcu_id": {"type": "string"}, "hours": {"type": "integer", "minimum": 1, "maximum": 168}}, ["dcu_id"]),
    _schema("weather", InvestigationTools.weather.__doc__,
            {"hours": {"type": "integer", "minimum": 1, "maximum": 168}}, []),
]
TOOL_NAMES = {s["function"]["name"] for s in TOOL_SCHEMAS}


def default_args(name: str, tools: InvestigationTools) -> Dict[str, Any]:
    """Reasonable arguments for each tool about the case's own meter (tests and the rule baseline)."""
    reg = tools.store.registry.loc[tools.meter]
    return {
        "report": {}, "meter_history": {"meter": tools.meter}, "neighbours": {"meter": tools.meter},
        "feeder_head": {"feeder": reg["feeder_id"]}, "other_feeders": {"substation": reg["substation_id"]},
        "substation": {"substation_id": reg["substation_id"]}, "asset": {"meter": tools.meter},
        "meters_like": {"meter": tools.meter, "attribute": "batch"}, "customer": {"meter": tools.meter},
        "maintenance": {"asset_id": tools.meter}, "weather": {},
        "dcu": {"dcu_id": reg["dcu_id"]} if isinstance(reg["dcu_id"], str) else {"dcu_id": "none"},
    }[name]
