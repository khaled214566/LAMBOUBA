"""
EnergyMind v5 — cause-driven event scheduler
============================================
Turns hidden root causes into what the simulation needs. For each cause:

* labelled meter episodes (``MeterEpisode``) with the physics parameters the
  integrator honours;
* effects at the feeder head and the substation (``HeadEffect``);
* precursor minutes with a raised WARNING/ERROR rate;
* maintenance and DCU records that state events, never diagnoses.

It also writes the answer key, which is the only place causes appear.

Placement order
---------------
1. v4's own meter-local sampler runs first. Its episodes for the 17 local labels
   give each family label its budget. Non-family episodes are kept as they are.
2. ``frequency_deviation`` grid events (priority 2), as in v4.
3. Grid and comms causes (F3, F4, F5, priority 1). They may mask non-family
   local episodes, as v4's grid events did.
4. Meter-local causes (F1, F2, F6, priority 0), only into time that is free on
   every meter they touch.

Traps are drawn while placing, so that about ``knobs.TRAP_FRACTION`` of all
cause events are traps.
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from src.data_gen.v5 import knobs
from src.data_gen.v5.causes import CAUSES, FAMILY_LABELS
from src.data_gen.v5.context import background_records, iso
from src.data_gen.v5.topology import Topology

_DATA_GEN_DIR = str(Path(__file__).resolve().parents[1])
if _DATA_GEN_DIR not in sys.path:
    sys.path.insert(0, _DATA_GEN_DIR)

from module3_spatial_sensor_engine import SpatialFeederEventScheduler  # noqa: E402

START_TS = pd.Timestamp("2026-11-13T00:00:00", tz="UTC")
DEFAULT_GRID_QUOTA = {"overvoltage": 400, "undervoltage": 400, "power_cut": 400, "frequency_deviation": 400}
FAMILY_LABEL_SET = {lab for labs in FAMILY_LABELS.values() for lab in labs}

OVER = (254.0, 268.0)
UNDER = (175.0, 204.0)

#: Labels each cause can produce; used to steer budget filling.
CAUSE_LABELS: Dict[str, Tuple[str, ...]] = {
    "end_of_life": ("device_fault",), "surge_damage": ("device_fault",), "bad_batch": ("device_fault",),
    "firmware_regression": ("device_fault",), "water_ingress": ("device_fault",),
    "sensor_ageing": ("meter_drift", "constant_bias"), "heat_stress": ("meter_drift",),
    "bad_calibration_after_swap": ("constant_bias",), "batch_calibration": ("constant_bias",),
    "loose_terminal": ("constant_bias",),
    "upstream_supply": ("overvoltage", "undervoltage"), "tap_misset": ("overvoltage", "undervoltage"),
    "feeder_overload": ("undervoltage",), "floating_neutral": ("overvoltage", "undervoltage"),
    "light_load_night": ("overvoltage",),
    "substation_outage": ("power_cut",), "feeder_breaker_trip": ("power_cut",), "cable_fault": ("power_cut",),
    "planned_outage": ("power_cut",), "customer_disconnection": ("power_cut",),
    "dcu_failure": ("dropout",), "plc_noise": ("missing_data",), "gprs_outage": ("missing_data",),
    "comms_module_fault": ("dropout",),
    "genuine_magnet_fraud": ("tamper_magnetic",), "external_field_false_alarm": ("tamper_magnetic",),
    "repeat_offender": ("tamper_magnetic",), "device_sensor_glitch": ("tamper_magnetic",),
}

#: The trap variant a cause can be placed as.
TRAP_VARIANTS: Dict[str, str] = {
    "surge_damage": "old_meter_surge",
    "end_of_life": "storm_end_of_life",
    "genuine_magnet_fraud": "neighbour_unrelated_tamper",
    "heat_stress": "old_meter_heat_stress",
    "dcu_failure": "old_meter_dcu_failure",
    "cable_fault": "cross_family_power_comms",
    "floating_neutral": "segment_over_in_feeder_event",
    "batch_calibration": "visit_before_batch_bias",
    "water_ingress": "old_meter_ingress",
    "device_sensor_glitch": "glitch_on_prior_offender",
}
WIDE_CAUSES = {"upstream_supply", "substation_outage"}


@dataclass(frozen=True)
class MeterEpisode:
    start: int
    end: int
    label: str
    params: Mapping[str, Any]


@dataclass
class CauseEvent:
    event_id: str
    family: str
    cause: str
    meters: List[str]
    representative: str
    start: int
    end: int
    is_trap: bool = False
    trap_kind: Optional[str] = None
    cross_family: bool = False


@dataclass
class HeadEffect:
    kind: str      # breaker_open | v_offset | current_spike | kw_zero | mv_offset | tap
    target: str    # feeder id or substation id
    start: int
    end: int
    value: float


@dataclass
class Schedule:
    meter_events: Dict[str, List[MeterEpisode]]
    grid_events: List[Tuple[int, int, str, str, str]]
    cause_events: List[CauseEvent]
    head_effects: List[HeadEffect]
    precursors: Dict[str, List[Tuple[int, int, float]]]
    maintenance: List[dict]
    dcu_log: List[dict]


class _NoRoom(Exception):
    """A placer could not find a valid spot; the caller draws again."""


class CauseScheduler:
    def __init__(self, topo: Topology, weather: pd.DataFrame, n_steps: int, seed: int = 42,
                 start: pd.Timestamp = START_TS):
        self.topo = topo
        self.weather = weather
        self.n_steps = n_steps
        self.seed = seed
        self.start_ts = start
        self.rng = np.random.default_rng(seed + 404)
        n_hours = int(math.ceil(n_steps / 60))
        self.storm = weather["storm"].to_numpy(bool)[:n_hours]
        self.hot = (weather["temp_C"].to_numpy() >= knobs.HEAT_C)[:n_hours]
        self.heavy = (weather["rain_mm"].to_numpy() >= knobs.HEAVY_RAIN_MM)[:n_hours]
        self.meter_ids = [m.meter_id for m in topo.meters]
        ages = {m.meter_id: (start.date() - m.install_date).days / 365.25 for m in topo.meters}
        self.old = {m for m, a in ages.items() if a >= knobs.OLD_METER_YEARS}
        self.ageing = {m for m, a in ages.items() if a >= knobs.AGEING_METER_YEARS}
        # Only some old meters wear out during the run; the rest are age decoys.
        old_sorted = sorted(self.old)
        n_eol = max(1, int(len(old_sorted) * 0.4)) if old_sorted else 0
        self.eol_pool = sorted(self.rng.choice(old_sorted, size=n_eol, replace=False)) if n_eol else []
        batches = sorted({m.batch_id for m in topo.meters})
        self.glitch_batches = list(self.rng.choice(batches, size=2, replace=False))
        self.result: Optional[Schedule] = None
        self.v4_local_counts: Dict[str, int] = {}
        self._arr: Dict[str, np.ndarray] = {}

    # ── bookkeeping ──────────────────────────────────────────────────────────
    def _reset(self) -> None:
        self.ep: Dict[str, List[MeterEpisode]] = {m: [] for m in self.meter_ids}
        self.iv: Dict[str, List[Tuple[int, int, int]]] = {m: [] for m in self.meter_ids}
        self.events: List[CauseEvent] = []
        self.head: List[HeadEffect] = []
        self.pre: Dict[str, List[Tuple[int, int, float]]] = {}
        self.maint: List[dict] = []
        self.dcu: List[dict] = []
        self.grid_events: List[Tuple[int, int, str, str, str]] = []
        self.counts: Dict[str, int] = {}

    def _free(self, meter: str, s: int, e: int, prio: int) -> bool:
        if s < 0 or e > self.n_steps or e <= s:
            return False
        return all(e <= a or s >= b for a, b, p in self.iv[meter] if p >= prio)

    def _all_free(self, meters: Sequence[str], s: int, e: int, prio: int) -> bool:
        return all(self._free(m, s, e, prio) for m in meters)

    def _add(self, meter: str, s: int, e: int, label: str, ev: Optional[str], prio: int,
             count: bool = True, **params: Any) -> None:
        p = dict(params)
        p["_prio"] = prio
        if ev is not None:
            p["_event"] = ev
        self.ep[meter].append(MeterEpisode(int(s), int(e), label, p))
        self.iv[meter].append((int(s), int(e), prio))
        if count:
            self.counts[label] = self.counts.get(label, 0) + 1

    def _bursts(self, meter: str, s: int, e: int, label: str, ev: str, prio: int, duty: float,
                **params: Any) -> None:
        """Intermittent effect: on-bursts separated by gaps; the first burst is long enough to anchor on."""
        t = s
        first = True
        while t < e:
            on = int(self.rng.integers(11, 16)) if first else int(self.rng.integers(2, 7))
            b_end = min(e, t + on)
            self._add(meter, t, b_end, label, ev, prio, count=first, _burst_of=s, **params)
            first = False
            gap = int(max(1, round(on * (1.0 - duty) / max(duty, 0.05) * self.rng.uniform(0.6, 1.4))))
            t = b_end + gap

    def _event(self, cause: str, meters: List[str], rep: str, trap: Optional[str] = None,
               cross: bool = False) -> CauseEvent:
        ev = CauseEvent(event_id=f"EV{len(self.events) + 1:05d}", family=CAUSES[cause].family, cause=cause,
                        meters=list(meters), representative=rep, start=0, end=0,
                        is_trap=trap is not None, trap_kind=trap, cross_family=cross)
        return ev

    def _commit(self, ev: CauseEvent) -> None:
        eps = [x for x in self.ep[ev.representative]
               if x.params.get("_event") == ev.event_id and not x.params.get("_earlier")]
        ev.start = min(x.start for x in eps)
        ev.end = max(x.end for x in eps)
        self.events.append(ev)

    def _ts(self, step: int) -> str:
        return iso(self.start_ts + pd.Timedelta(minutes=int(step)))

    def _maint(self, step: int, kind: str, asset: str, action: str, ev: str) -> None:
        self.maint.append({"ts": self._ts(step), "asset_kind": kind, "asset_id": asset, "action": action,
                           "_event": ev})

    def _dcu_row(self, step: int, dcu: str, event: str, value: float, ev: str) -> None:
        self.dcu.append({"ts": self._ts(step), "dcu_id": dcu, "event": event, "value": float(value), "_event": ev})

    # ── random helpers ───────────────────────────────────────────────────────
    def _dur(self) -> int:
        if self.rng.random() < 0.25:
            return int(self.rng.integers(60, 240))
        return int(self.rng.integers(5, 50))

    def _start(self, dur: int, lo: int = 0) -> int:
        hi = self.n_steps - dur
        if hi <= lo:
            raise _NoRoom
        return int(self.rng.integers(lo, hi))

    def _pick(self, seq: Sequence[Any]) -> Any:
        if not seq:
            raise _NoRoom
        return seq[int(self.rng.integers(0, len(seq)))]

    def _hour_in(self, mask: np.ndarray) -> int:
        hours = np.flatnonzero(mask)
        if len(hours) == 0:
            raise _NoRoom
        return int(hours[int(self.rng.integers(0, len(hours)))])

    def _hour_window(self, hours_of_day: Sequence[int], dur: int) -> int:
        days = self.n_steps // 1440
        if days == 0:
            raise _NoRoom
        d = int(self.rng.integers(0, days))
        h = int(self._pick(list(hours_of_day)))
        s = d * 1440 + h * 60 + int(self.rng.integers(0, 60))
        if s + dur > self.n_steps:
            raise _NoRoom
        return s

    def _age_ok(self, m: str, want_old: Optional[bool]) -> bool:
        return want_old is None or ((m in self.old) == want_old)

    def _meters_where(self, pred: Callable[[Any], bool]) -> List[str]:
        return [m.meter_id for m in self.topo.meters if pred(m)]

    # ── F1 device_fault (local) ──────────────────────────────────────────────
    def _end_of_life(self, trap: Optional[str]) -> CauseEvent:
        m = self._pick(self.eol_pool)
        dur = self._dur()
        if trap:
            h = self._hour_in(self.storm)
            s = h * 60 + int(self.rng.integers(0, 60))
        else:
            s = self._start(dur)
        if not self._free(m, s, s + dur, 0):
            raise _NoRoom
        ev = self._event("end_of_life", [m], m, trap)
        self._add(m, s, s + dur, "device_fault", ev.event_id, 0)
        lead = int(self.rng.integers(*knobs.PRECURSOR_HOURS)) * 60
        self.pre.setdefault(m, []).append((max(0, s - lead), s, float(self.rng.uniform(*knobs.PRECURSOR_RATE))))
        return ev

    def _surge_damage(self, trap: Optional[str]) -> CauseEvent:
        h = self._hour_in(self.storm)
        s = h * 60 + int(self.rng.integers(0, 60))
        segs = [sg for sg, ms in self.topo.segments.items() if len(ms) >= 2]
        if trap:
            segs = [sg for sg in segs if any(m in self.old for m in self.topo.segments[sg])]
        seg = self._pick(segs)
        ms = self.topo.segments[seg]
        k = int(self.rng.integers(2, min(5, len(ms)) + 1))
        chosen = list(self.rng.choice(ms, size=k, replace=False))
        if trap:
            olds = [m for m in ms if m in self.old]
            rep = self._pick(olds)
            if rep not in chosen:
                chosen[0] = rep
        else:
            rep = self._pick(chosen)
        dur = self._dur()
        if not self._all_free(chosen, s, s + dur + 3, 0):
            raise _NoRoom
        ev = self._event("surge_damage", chosen, rep, trap)
        for m in chosen:
            j = 0 if m == rep else int(self.rng.integers(0, 3))
            self._add(m, s + j, min(self.n_steps, s + j + dur), "device_fault", ev.event_id, 0)
        lead = int(self.rng.integers(*knobs.SURGE_LEAD_MIN))
        feeder = self.topo.feeder_of(rep)
        self.head.append(HeadEffect("v_offset", feeder, max(0, s - lead), max(1, s - lead + 2),
                                    float(self.rng.uniform(*knobs.SURGE_HEAD_SPIKE_V))))
        return ev

    def _batch_group(self, batch: str, k: int, want_old: Optional[bool] = False) -> List[str]:
        pool = [m.meter_id for m in self.topo.meters if m.batch_id == batch and self._age_ok(m.meter_id, want_old)]
        if len(pool) < k:
            raise _NoRoom
        for _ in range(20):
            chosen = list(self.rng.choice(pool, size=k, replace=False))
            if len({self.topo.feeder_of(m) for m in chosen}) >= 2:
                return chosen
        raise _NoRoom

    def _staggered(self, cause: str, chosen: List[str], starts: List[int], label: str,
                   **params: Any) -> CauseEvent:
        order = sorted(zip(starts, chosen))
        durs = [self._dur() for _ in order]
        if not all(self._free(m, s, s + d, 0) for (s, m), d in zip(order, durs)):
            raise _NoRoom
        rep = order[-1][1]
        ev = self._event(cause, [m for _, m in order], rep)
        for (s, m), d in zip(order, durs):
            self._add(m, s, s + d, label, ev.event_id, 0, **params)
        return ev

    def _bad_batch(self, trap: Optional[str]) -> CauseEvent:
        batch = self._pick(sorted({m.batch_id for m in self.topo.meters}))
        chosen = self._batch_group(batch, int(self.rng.integers(2, 5)))
        t0 = self._start(4 * 1440 + 240)
        starts = [t0 + int(self.rng.integers(0, 4 * 1440)) for _ in chosen]
        return self._staggered("bad_batch", chosen, starts, "device_fault")

    def _firmware_regression(self, trap: Optional[str]) -> CauseEvent:
        batch = self._pick(sorted({m.batch_id for m in self.topo.meters}))
        chosen = self._batch_group(batch, int(self.rng.integers(2, 5)), want_old=None)
        t0 = self._start(12 * 60 + 240)
        starts = [t0 + int(self.rng.integers(60, 480)) for _ in chosen]
        ev = self._staggered("firmware_regression", chosen, starts, "device_fault")
        self._maint(t0, "batch", batch, f"firmware update pushed to batch {batch}", ev.event_id)
        others = [m.meter_id for m in self.topo.meters if m.batch_id == batch and m.meter_id not in chosen]
        if others:
            n = min(len(others), int(self.rng.integers(3, 7)))
            for m in self.rng.choice(others, size=n, replace=False):
                self.pre.setdefault(str(m), []).append(
                    (t0, min(self.n_steps, t0 + 12 * 60), float(self.rng.uniform(*knobs.PRECURSOR_RATE))))
        return ev

    def _water_ingress(self, trap: Optional[str]) -> CauseEvent:
        h = self._hour_in(self.heavy)
        m = self._pick(self._meters_where(
            lambda x: x.location == "outdoor" and (not trap or x.meter_id in self.old)))
        s = (h + int(self.rng.integers(6, 49))) * 60 + int(self.rng.integers(0, 60))
        dur = self._dur()
        if not self._free(m, s, s + dur, 0):
            raise _NoRoom
        ev = self._event("water_ingress", [m], m, trap)
        self._add(m, s, s + dur, "device_fault", ev.event_id, 0)
        self.pre.setdefault(m, []).append((h * 60, s, float(self.rng.uniform(*knobs.PRECURSOR_RATE)) * 1.5))
        return ev

    # ── F2 meter_drift / constant_bias (local) ───────────────────────────────
    def _sensor_ageing(self, trap: Optional[str], want: Optional[str] = None) -> CauseEvent:
        m = self._pick(sorted(self.ageing))
        label = want or ("meter_drift" if self.rng.random() < 0.7 else "constant_bias")
        dur = self._dur()
        s = self._start(dur)
        if not self._free(m, s, s + dur, 0):
            raise _NoRoom
        ev = self._event("sensor_ageing", [m], m)
        self._add(m, s, s + dur, label, ev.event_id, 0, drift_rate=float(self.rng.uniform(0.05, 0.15)))
        return ev

    def _hot_windows(self) -> List[Tuple[int, int]]:
        wins, h = [], 0
        while h < len(self.hot):
            if self.hot[h]:
                a = h
                while h < len(self.hot) and self.hot[h]:
                    h += 1
                if h - a >= 2:
                    wins.append((a, h))
            h += 1
        return wins

    def _heat_stress(self, trap: Optional[str]) -> CauseEvent:
        a, b = self._pick(self._hot_windows())
        model = self._pick(sorted({m.model for m in self.topo.meters}))
        pool = [m.meter_id for m in self.topo.meters if m.model == model]
        k = int(self.rng.integers(3, 5))
        chosen = list(self.rng.choice(pool, size=min(k, len(pool)), replace=False))
        if len({self.topo.feeder_of(m) for m in chosen}) < 2:
            raise _NoRoom
        if trap:
            olds = [m for m in chosen if m in self.old]
            if not olds:
                raise _NoRoom
            rep = olds[0]
        else:
            rep = self._pick(chosen)
        span = int(self.rng.integers(min(120, (b - a) * 60 - 20), min(240, (b - a) * 60 - 20) + 1))
        w0 = a * 60 + int(self.rng.integers(0, max(1, (b - a) * 60 - span)))
        wins = {}
        for m in chosen:
            s = w0 + int(self.rng.integers(0, 10))
            e = w0 + span - int(self.rng.integers(0, 10))
            if not self._free(m, s, e, 0):
                raise _NoRoom
            wins[m] = (s, e)
        ev = self._event("heat_stress", chosen, rep, trap)
        for m, (s, e) in wins.items():
            self._add(m, s, e, "meter_drift", ev.event_id, 0)
        return ev

    def _bad_calibration_after_swap(self, trap: Optional[str]) -> CauseEvent:
        m = self._pick(self.meter_ids)
        dur = self._dur()
        t0 = self._start(dur + 60)
        s = t0 + int(self.rng.integers(1, 60))
        if not self._free(m, s, s + dur, 0):
            raise _NoRoom
        ev = self._event("bad_calibration_after_swap", [m], m)
        self._add(m, s, s + dur, "constant_bias", ev.event_id, 0)
        self._maint(t0, "meter", m, "meter replaced", ev.event_id)
        return ev

    def _batch_calibration(self, trap: Optional[str]) -> CauseEvent:
        batch = self._pick(sorted({m.batch_id for m in self.topo.meters}))
        chosen = self._batch_group(batch, int(self.rng.integers(3, 6)), want_old=None)
        scale = float(self.rng.choice([0.70, 0.80, 1.25, 1.35]))
        starts = [self._start(240, lo=6 * 1440 if trap else 0) for _ in chosen]
        ev = self._staggered("batch_calibration", chosen, starts, "constant_bias", bias_scale=scale)
        if trap:
            # A recent visit to the representative points at a loose terminal; the batch says otherwise.
            ev.is_trap, ev.trap_kind = True, trap
            rep_start = max(starts)
            self._maint(rep_start - int(self.rng.integers(1, 6)) * 1440, "meter", ev.representative,
                        "inspection visit", ev.event_id)
        return ev

    def _loose_terminal(self, trap: Optional[str]) -> CauseEvent:
        m = self._pick(self.meter_ids)
        dur = max(30, self._dur())
        s = self._start(dur)
        windows = [(s, s + dur)]
        if not self._free(m, s, s + dur, 0):
            raise _NoRoom
        ev = self._event("loose_terminal", [m], m)
        self._bursts(m, *windows[0], "constant_bias", ev.event_id, 0, float(self.rng.uniform(0.4, 0.7)),
                     neutral_scale=(0.6, 0.85))
        action = "terminal tightened" if self.rng.random() < 0.5 else "inspection visit"
        self._maint(s - int(self.rng.integers(1, 8)) * 1440 + int(self.rng.integers(0, 600)), "meter", m, action,
                    ev.event_id)
        return ev

    # ── F6 tamper_magnetic (local) ───────────────────────────────────────────
    def _genuine_magnet_fraud(self, trap: Optional[str]) -> CauseEvent:
        changed = self._meters_where(lambda x: x.occupant_change is not None)
        if trap:
            pool = [m for m in self.meter_ids if len(self.topo.segments[self.topo.meter(m).segment_id]) >= 2]
        else:
            pool = changed if (changed and self.rng.random() < 0.4) else self.meter_ids
        m = self._pick(pool)
        dur = self._dur()
        s = self._start(dur)
        if not self._free(m, s, s + dur, 0):
            raise _NoRoom
        if trap:
            seg = self.topo.segments[self.topo.meter(m).segment_id]
            nb = self._pick([x for x in seg if x != m])
            s2 = s + int(self.rng.integers(-10, 11))
            d2 = self._dur()
            if not self._free(nb, s2, s2 + d2, 0):
                raise _NoRoom
        ev = self._event("genuine_magnet_fraud", [m], m, trap)
        self._add(m, s, s + dur, "tamper_magnetic", ev.event_id, 0)
        if trap:
            self._commit(ev)
            other = self._event("genuine_magnet_fraud", [nb], nb)
            self._add(nb, s2, s2 + d2, "tamper_magnetic", other.event_id, 0)
            return other
        return ev

    def _external_field_false_alarm(self, trap: Optional[str]) -> CauseEvent:
        seg = self._pick([sg for sg, ms in self.topo.segments.items() if len(ms) >= 2])
        ms = self.topo.segments[seg]
        k = int(self.rng.integers(2, min(4, len(ms)) + 1))
        i0 = int(self.rng.integers(0, len(ms) - k + 1))
        chosen = ms[i0:i0 + k]
        dur = self._dur()
        s = self._start(dur + 4)
        if not self._all_free(chosen, s, s + dur + 4, 0):
            raise _NoRoom
        rep = self._pick(chosen)
        ev = self._event("external_field_false_alarm", chosen, rep)
        for m in chosen:
            j = 0 if m == rep else int(self.rng.integers(0, 4))
            self._add(m, s + j, s + j + dur, "tamper_magnetic", ev.event_id, 0, suppression=1.0, flag_always=True)
        return ev

    def _repeat_offender(self, trap: Optional[str]) -> CauseEvent:
        m = self._pick(self._meters_where(lambda x: x.prior_fraud_cases >= 1))
        d1, d2 = self._dur(), self._dur()
        s2 = self._start(d2, lo=3 * 1440)
        s1 = s2 - int(self.rng.integers(2 * 1440, max(2 * 1440 + 1, s2 - d1)))
        if s1 < 0 or not (self._free(m, s1, s1 + d1, 0) and self._free(m, s2, s2 + d2, 0)) or s1 + d1 > s2:
            raise _NoRoom
        ev = self._event("repeat_offender", [m], m)
        self._add(m, s1, s1 + d1, "tamper_magnetic", ev.event_id, 0, _earlier=True)
        self._add(m, s2, s2 + d2, "tamper_magnetic", ev.event_id, 0)
        return ev

    def _device_sensor_glitch(self, trap: Optional[str]) -> CauseEvent:
        m = self._pick(self._meters_where(
            lambda x: x.batch_id in self.glitch_batches and (not trap or x.prior_fraud_cases >= 1)))
        dur = self._dur()
        s = self._start(dur)
        if not self._free(m, s, s + dur, 0):
            raise _NoRoom
        ev = self._event("device_sensor_glitch", [m], m, trap)
        self._add(m, s, s + dur, "tamper_magnetic", ev.event_id, 0, suppression=1.0, flag_always=True)
        return ev

    # ── F3 over/undervoltage (grid, priority 1) ─────────────────────────────
    def _grid_dur(self, lo: int = 15, hi: int = 45) -> int:
        return int(self.rng.integers(lo, hi))

    def _sign(self, want: Optional[str]) -> int:
        if want == "overvoltage":
            return 1
        if want == "undervoltage":
            return -1
        return 1 if self.counts.get("overvoltage", 0) <= self.counts.get("undervoltage", 0) else -1

    def _vr(self, sign: int) -> Tuple[float, float]:
        return OVER if sign > 0 else UNDER

    def _upstream_supply(self, trap: Optional[str], want: Optional[str] = None) -> CauseEvent:
        sub = self._pick(sorted(self.topo.substations))
        ms = [m for f in self.topo.substations[sub] for m in self.topo.feeder_meters(f)]
        dur = self._grid_dur()
        s = self._start(dur)
        if not self._all_free(ms, s, s + dur, 1):
            raise _NoRoom
        sign = self._sign(want)
        ev = self._event("upstream_supply", ms, self._pick(ms))
        lab = "overvoltage" if sign > 0 else "undervoltage"
        for m in ms:
            self._add(m, s, s + dur, lab, ev.event_id, 1, v_range=self._vr(sign))
        self.head.append(HeadEffect("mv_offset", sub, s, s + dur, sign * float(self.rng.uniform(*knobs.MV_OFFSET_KV))))
        return ev

    def _tap_misset(self, trap: Optional[str], want: Optional[str] = None) -> CauseEvent:
        feeder = self._pick(self.topo.feeders)
        ms = self.topo.feeder_meters(feeder)
        dur = self._grid_dur(15, 60)
        s = self._start(dur, lo=31)
        if not self._all_free(ms, s, s + dur, 1):
            raise _NoRoom
        sign = self._sign(want)
        pos = sign * int(self.rng.integers(*knobs.TAP_POSITIONS))
        ev = self._event("tap_misset", ms, self._pick(ms))
        lab = "overvoltage" if sign > 0 else "undervoltage"
        for m in ms:
            self._add(m, s, s + dur, lab, ev.event_id, 1, v_range=self._vr(sign))
        t_change = s - int(self.rng.integers(0, 31))
        self._maint(t_change, "feeder", feeder, f"tap changed to position {pos}", ev.event_id)
        self._maint(s + dur, "feeder", feeder, "tap changed to position 0", ev.event_id)
        self.head.append(HeadEffect("tap", feeder, t_change, s + dur, float(pos)))
        return ev

    def _feeder_overload(self, trap: Optional[str], want: Optional[str] = None) -> CauseEvent:
        feeder = self._pick(self.topo.feeders)
        ms = self.topo.feeder_meters(feeder)
        far = ms[len(ms) // 2:]
        if len(far) < 2:
            raise _NoRoom
        dur = self._grid_dur(20, 60)
        if self.rng.random() < 0.5 and self.hot.any():
            s = self._hour_in(self.hot) * 60 + int(self.rng.integers(0, 30))
        else:
            s = self._hour_window(range(17, 22), dur)
        if not self._all_free(far, s, s + dur, 1):
            raise _NoRoom
        ev = self._event("feeder_overload", far, self._pick(far))
        n = len(far)
        for rank, m in enumerate(far):
            frac = rank / max(1, n - 1)
            hi = 204.0 - 14.0 * frac
            self._add(m, s, s + dur, "undervoltage", ev.event_id, 1, v_range=(hi - 10.0, hi))
        self.head.append(HeadEffect("current_spike", feeder, s, s + dur,
                                    float(self.rng.uniform(*knobs.OVERLOAD_CURRENT_SPIKE_A))))
        self.head.append(HeadEffect("v_offset", feeder, s, s + dur, -float(self.rng.uniform(2.0, 4.0))))
        return ev

    def _floating_neutral_on(self, seg: str, s: int, dur: int, prio: int,
                             trap: Optional[str] = None) -> CauseEvent:
        ms = self.topo.segments[seg]
        order = list(self.rng.permutation(ms))
        half = max(1, len(order) // 2)
        ev = self._event("floating_neutral", list(ms), self._pick(ms), trap)
        for i, m in enumerate(order):
            if i < half:
                self._add(m, s, s + dur, "overvoltage", ev.event_id, prio, v_range=(254.0, 268.0))
            else:
                self._add(m, s, s + dur, "undervoltage", ev.event_id, prio, v_range=(175.0, 200.0))
        return ev

    def _floating_neutral(self, trap: Optional[str], want: Optional[str] = None) -> CauseEvent:
        if trap:
            return self._segment_over_in_feeder_event()
        seg = self._pick([sg for sg, ms in self.topo.segments.items() if len(ms) >= 2])
        dur = self._grid_dur()
        s = self._start(dur)
        if not self._all_free(self.topo.segments[seg], s, s + dur, 1):
            raise _NoRoom
        return self._floating_neutral_on(seg, s, dur, 1)

    def _light_load_night_at(self, feeder: str, s: int, dur: int, exclude: Sequence[str] = ()) -> CauseEvent:
        ms = self.topo.feeder_meters(feeder)
        far = ms[(2 * len(ms)) // 3:]
        reps = [m for m in far if m not in exclude]
        if len(far) < 2 or not reps or not self._all_free(far, s, s + dur, 1):
            raise _NoRoom
        ev = self._event("light_load_night", far, self._pick(reps))
        n = len(far)
        for rank, m in enumerate(far):
            lo = 254.0 + 6.0 * rank / max(1, n - 1)
            self._add(m, s, s + dur, "overvoltage", ev.event_id, 1, v_range=(lo, lo + 8.0))
        self.head.append(HeadEffect("v_offset", feeder, s, s + dur, float(self.rng.uniform(*knobs.LIGHT_LOAD_HEAD_V))))
        return ev

    def _light_load_night(self, trap: Optional[str], want: Optional[str] = None) -> CauseEvent:
        dur = self._grid_dur(20, 60)
        return self._light_load_night_at(self._pick(self.topo.feeders), self._hour_window(range(0, 5), dur), dur)

    def _segment_over_in_feeder_event(self) -> CauseEvent:
        """Trap: a floating neutral on one segment during a feeder-wide light-load-night event."""
        feeder = self._pick(self.topo.feeders)
        segs = [sg for sg in self.topo.segments if sg.startswith(feeder + "_") and len(self.topo.segments[sg]) >= 2]
        seg = self._pick(segs)
        dur = self._grid_dur(30, 60)
        s = self._hour_window(range(0, 4), dur)
        seg_ms = self.topo.segments[seg]
        if not self._all_free(seg_ms, s, s + dur, 2):
            raise _NoRoom
        lln = self._light_load_night_at(feeder, s, dur, exclude=seg_ms)
        self._commit(lln)
        inner = int(self.rng.integers(5, max(6, dur // 3)))
        return self._floating_neutral_on(seg, s + inner, dur - inner, 2, trap="segment_over_in_feeder_event")

    # ── F4 power_cut (grid, priority 1) ──────────────────────────────────────
    def _substation_outage(self, trap: Optional[str], want: Optional[str] = None) -> CauseEvent:
        sub = self._pick(sorted(self.topo.substations))
        ms = [m for f in self.topo.substations[sub] for m in self.topo.feeder_meters(f)]
        dur = self._grid_dur(15, 60)
        s = self._start(dur)
        if not self._all_free(ms, s, s + dur, 1):
            raise _NoRoom
        ev = self._event("substation_outage", ms, self._pick(ms))
        for m in ms:
            self._add(m, s, s + dur, "power_cut", ev.event_id, 1)
        self.head.append(HeadEffect("kw_zero", sub, s, s + dur, 0.0))
        for f in self.topo.substations[sub]:
            self.head.append(HeadEffect("breaker_open", f, s, s + dur, 0.0))
        return ev

    def _feeder_breaker_trip(self, trap: Optional[str], want: Optional[str] = None) -> CauseEvent:
        feeder = self._pick(self.topo.feeders)
        ms = self.topo.feeder_meters(feeder)
        dur = self._grid_dur(15, 60)
        s = self._start(dur, lo=4)
        if not self._all_free(ms, s, s + dur, 1):
            raise _NoRoom
        ev = self._event("feeder_breaker_trip", ms, self._pick(ms))
        for m in ms:
            self._add(m, s, s + dur, "power_cut", ev.event_id, 1)
        lead = int(self.rng.integers(1, 4))
        self.head.append(HeadEffect("current_spike", feeder, s - lead, s, float(self.rng.uniform(*knobs.TRIP_CURRENT_SPIKE_A))))
        self.head.append(HeadEffect("breaker_open", feeder, s, s + dur, 0.0))
        return ev

    def _cable_fault(self, trap: Optional[str], want: Optional[str] = None) -> CauseEvent:
        seg = self._pick(list(self.topo.segments))
        ms = self.topo.segments[seg]
        dur = self._grid_dur(15, 60)
        s = self._start(dur)
        if not self._all_free(ms, s, s + dur, 1):
            raise _NoRoom
        rep = self._pick(ms)
        cross = trap == "cross_family_power_comms"
        ev = self._event("cable_fault", ms, rep, trap, cross=cross)
        for m in ms:
            extra = {"comms_lost": True} if (cross and m == rep) else {}
            self._add(m, s, s + dur, "power_cut", ev.event_id, 1, **extra)
        return ev

    def _planned_outage(self, trap: Optional[str], want: Optional[str] = None) -> CauseEvent:
        feeder = self._pick(self.topo.feeders)
        ms = self.topo.feeder_meters(feeder)
        dur = self._grid_dur(30, 60)
        s = self._start(dur, lo=24 * 60)
        if not self._all_free(ms, s, s + dur, 1):
            raise _NoRoom
        ev = self._event("planned_outage", ms, self._pick(ms))
        for m in ms:
            self._add(m, s, s + dur, "power_cut", ev.event_id, 1)
        fmt = "%Y-%m-%d %H:%M"
        a = (self.start_ts + pd.Timedelta(minutes=s)).strftime(fmt)
        b = (self.start_ts + pd.Timedelta(minutes=s + dur)).strftime("%H:%M")
        ann = s - int(self.rng.integers(24 * 60, 72 * 60))
        self._maint(ann, "feeder", feeder, f"planned outage {a}–{b}", ev.event_id)
        self.head.append(HeadEffect("breaker_open", feeder, s, s + dur, 0.0))
        return ev

    def _customer_disconnection(self, trap: Optional[str], want: Optional[str] = None) -> CauseEvent:
        m = self._pick(self.meter_ids)
        dur = self._grid_dur(30, 240)
        s = self._start(dur)
        if not self._free(m, s, s + dur, 1):
            raise _NoRoom
        ev = self._event("customer_disconnection", [m], m)
        self._add(m, s, s + dur, "power_cut", ev.event_id, 1)
        self._maint(s, "meter", m, "customer disconnected (non-payment)", ev.event_id)
        self._maint(s + dur, "meter", m, "customer reconnected", ev.event_id)
        return ev

    # ── F5 dropout / missing_data (comms, priority 1) ───────────────────────
    def _dcu_failure(self, trap: Optional[str], want: Optional[str] = None) -> CauseEvent:
        dcu = self._pick(sorted(self.topo.dcus))
        ms = self.topo.dcus[dcu]
        if trap:
            olds = [m for m in ms if m in self.old]
            rep = self._pick(olds)
        else:
            rep = self._pick(ms)
        dur = self._dur()
        s = self._start(dur)
        if not self._all_free(ms, s, s + dur, 1):
            raise _NoRoom
        ev = self._event("dcu_failure", ms, rep, trap)
        for m in ms:
            self._add(m, s, s + dur, "dropout", ev.event_id, 1)
        self._dcu_row(s, dcu, "link_down", 0.0, ev.event_id)
        self._dcu_row(s + dur, dcu, "link_up", 0.0, ev.event_id)
        return ev

    def _plc_noise(self, trap: Optional[str], want: Optional[str] = None) -> CauseEvent:
        feeder = self._pick(self.topo.feeders)
        ms = [m for m in self.topo.feeder_meters(feeder) if self.topo.meter(m).comm_channel == "G3-PLC"]
        if len(ms) < 2:
            raise _NoRoom
        dur = int(self.rng.integers(30, 121))
        s = self._hour_window(range(17, 22), dur)
        if not self._all_free(ms, s, s + dur, 1):
            raise _NoRoom
        ev = self._event("plc_noise", ms, self._pick(ms))
        duty = float(self.rng.uniform(0.3, 0.6))
        for m in ms:
            self._bursts(m, s, s + dur, "missing_data", ev.event_id, 1, duty)
        for d in sorted({self.topo.meter(m).dcu_id for m in ms}):
            for _ in range(int(self.rng.integers(1, 4))):
                self._dcu_row(s + int(self.rng.integers(0, dur)), d, "packet_loss_burst",
                              round(float(self.rng.uniform(20.0, 60.0)), 1), ev.event_id)
        return ev

    def _gprs_outage(self, trap: Optional[str], want: Optional[str] = None) -> CauseEvent:
        fs = self.topo.feeders
        k = int(self.rng.integers(2, 5))
        i0 = int(self.rng.integers(0, len(fs) - k + 1))
        ms = [m for f in fs[i0:i0 + k] for m in self.topo.feeder_meters(f)
              if self.topo.meter(m).comm_channel == "Cellular-4G"]
        dur = self._dur()
        s = self._start(dur)
        if len(ms) < 2 or not self._all_free(ms, s, s + dur, 1):
            raise _NoRoom
        ev = self._event("gprs_outage", ms, self._pick(ms))
        for m in ms:
            self._add(m, s, s + dur, "missing_data", ev.event_id, 1)
        return ev

    def _comms_module_fault(self, trap: Optional[str], want: Optional[str] = None) -> CauseEvent:
        pool = sorted(self.old) if self.rng.random() < 0.5 else self.meter_ids
        m = self._pick(pool)
        dur = self._dur()
        s = self._start(dur)
        if not self._free(m, s, s + dur, 1):
            raise _NoRoom
        ev = self._event("comms_module_fault", [m], m)
        self._add(m, s, s + dur, "dropout", ev.event_id, 1)
        return ev

    # ── driver ───────────────────────────────────────────────────────────────
    def _place(self, cause: str, trap: Optional[str] = None, want: Optional[str] = None,
               tries: int = 60) -> bool:
        fn = getattr(self, f"_{cause}")
        for _ in range(tries):
            snapshot = self._snapshot()
            try:
                ev = fn(trap, want) if want is not None else fn(trap)
            except _NoRoom:
                self._restore(snapshot)
                continue
            self._commit(ev)
            return True
        return False

    def _snapshot(self) -> Tuple:
        return ({m: len(v) for m, v in self.ep.items()}, len(self.events), len(self.head), len(self.maint),
                len(self.dcu), {m: len(v) for m, v in self.pre.items()}, dict(self.counts))

    def _restore(self, snap: Tuple) -> None:
        ep_len, n_ev, n_head, n_maint, n_dcu, pre_len, counts = snap
        for m, n in ep_len.items():
            del self.ep[m][n:]
            del self.iv[m][n:]
        del self.events[n_ev:]
        del self.head[n_head:]
        del self.maint[n_maint:]
        del self.dcu[n_dcu:]
        for m in list(self.pre):
            n = pre_len.get(m, 0)
            del self.pre[m][n:]
            if not self.pre[m]:
                del self.pre[m]
        self.counts = counts

    def _trap_wanted(self) -> bool:
        traps = sum(e.is_trap for e in self.events)
        return traps < knobs.TRAP_FRACTION * (len(self.events) + 1)

    def _fill(self, families: Sequence[str], budgets: Dict[str, int]) -> None:
        causes = [c for c in CAUSES.values() if c.family in families]
        # Phase A: a minimum number of events per cause.
        for c in causes:
            need = 4 if c.id in WIDE_CAUSES else 6
            for _ in range(need):
                self._place_maybe_trap(c.id)
        # Phase B: fill each label's budget.
        misses: Dict[str, int] = {}
        while True:
            under = [lab for f in families for lab in FAMILY_LABELS[f] if self.counts.get(lab, 0) < budgets[lab]]
            if not under:
                break
            # A cause that keeps failing has run out of room (e.g. hot windows are full); stop drawing it.
            options = [c.id for c in causes if c.id not in WIDE_CAUSES and misses.get(c.id, 0) < 15
                       and set(CAUSE_LABELS[c.id]) & set(under)]
            if not options:
                break
            cause = options[int(self.rng.integers(0, len(options)))]
            want = None
            if len(CAUSE_LABELS[cause]) > 1:
                labs = [lab for lab in CAUSE_LABELS[cause] if lab in under]
                want = labs[int(self.rng.integers(0, len(labs)))]
            if self._place_maybe_trap(cause, want):
                misses[cause] = 0
            else:
                misses[cause] = misses.get(cause, 0) + 1

    def _place_maybe_trap(self, cause: str, want: Optional[str] = None) -> bool:
        if cause in TRAP_VARIANTS and self._trap_wanted():
            if self._place(cause, TRAP_VARIANTS[cause], want, tries=30):
                return True
        return self._place(cause, None, want)

    def schedule(self, anomaly_fraction: float = 0.18, long_episode_fraction: float = 0.25,
                 grid_quota: Optional[Dict[str, int]] = None) -> Schedule:
        quota = dict(DEFAULT_GRID_QUOTA if grid_quota is None else grid_quota)
        self._reset()

        # 1. v4's local sampler sets the budgets; non-family episodes are kept as they are.
        v4 = SpatialFeederEventScheduler(n_steps=self.n_steps, seed=self.seed + 303)
        v4.schedule_meter_local_events(self.meter_ids, target_anomaly_fraction=anomaly_fraction,
                                       long_episode_fraction=long_episode_fraction)
        self.v4_local_counts = {}
        for m, eps in v4.meter_events.items():
            for s, e, lab in eps:
                self.v4_local_counts[lab] = self.v4_local_counts.get(lab, 0) + 1
                if lab not in FAMILY_LABEL_SET:
                    self._add(m, s, e, lab, None, 0)

        # 2. Grid-wide frequency deviations (priority 2), v4's quota and durations.
        n_freq = int(math.ceil(quota.get("frequency_deviation", 0) / max(1, len(self.meter_ids))))
        for _ in range(n_freq):
            for _try in range(400):
                dur = int(self.rng.integers(10, 35))
                s = int(self.rng.integers(0, max(1, self.n_steps - dur)))
                if all(e <= s or s + dur <= a for a, e, *_ in self.grid_events):
                    self.grid_events.append((s, s + dur, "frequency_deviation", "GRID", "ALL"))
                    for m in self.meter_ids:
                        self._add(m, s, s + dur, "frequency_deviation", None, 2)
                    break

        # 3. Grid and comms causes.
        budgets = {
            "overvoltage": quota.get("overvoltage", 400),
            "undervoltage": quota.get("undervoltage", 400),
            "power_cut": quota.get("power_cut", 400),
            "dropout": self.v4_local_counts.get("dropout", 0),
            "missing_data": self.v4_local_counts.get("missing_data", 0),
        }
        for _ in range(knobs.CROSS_FAMILY_MIN):
            self._place("cable_fault", "cross_family_power_comms")
        self._fill(["F3", "F4", "F5"], budgets)

        # 4. Meter-local causes into free time.
        for lab in ("device_fault", "meter_drift", "constant_bias", "tamper_magnetic"):
            budgets[lab] = self.v4_local_counts.get(lab, 0)
        self._fill(["F1", "F2", "F6"], budgets)

        # 5. Top up traps if placement fell short.
        local_traps = [c for c in TRAP_VARIANTS if CAUSES[c].family in ("F1", "F2", "F6")]
        for i in range(300):
            if sum(e.is_trap for e in self.events) >= knobs.TRAP_FRACTION * len(self.events):
                break
            c = local_traps[i % len(local_traps)]
            self._place(c, TRAP_VARIANTS[c], tries=30)
        return self._finalize()

    def _finalize(self) -> Schedule:
        """Adds the background records, sorts everything and builds the per-step index."""
        maint_bg, dcu_bg = background_records(self.topo, self.weather, self.seed, max(1, self.n_steps // 1440))
        maint = sorted(maint_bg + self.maint, key=lambda r: (r["ts"], r["asset_id"], r["action"]))
        dcu = sorted(dcu_bg + self.dcu, key=lambda r: (r["ts"], r["dcu_id"], r["event"]))
        for eps in self.ep.values():
            eps.sort(key=lambda x: (x.start, x.params.get("_prio", 0)))
        self.events.sort(key=lambda e: (e.start, e.event_id))
        self._build_index()
        self.result = Schedule(
            meter_events=self.ep,
            grid_events=list(self.grid_events),
            cause_events=list(self.events),
            head_effects=sorted(self.head, key=lambda h: (h.start, h.target, h.kind)),
            precursors=self.pre,
            maintenance=maint,
            dcu_log=dcu,
        )
        return self.result

    def _build_index(self) -> None:
        self._arr = {}
        for m, eps in self.ep.items():
            arr = np.full(self.n_steps, -1, dtype=np.int32)
            for prio in (0, 1, 2):
                for i, x in enumerate(eps):
                    if x.params.get("_prio", 0) == prio:
                        arr[x.start:x.end] = i
            self._arr[m] = arr

    def active(self, meter_id: str, step: int) -> Optional[MeterEpisode]:
        i = int(self._arr[meter_id][step])
        return None if i < 0 else self.ep[meter_id][i]

    def label_array(self, meter_id: str) -> np.ndarray:
        """Episode index per step for one meter (-1 where no episode is active)."""
        return self._arr[meter_id]

    def answer_key(self) -> pd.DataFrame:
        rows = []
        for ev in self.result.cause_events:
            label = next(x.label for x in self.ep[ev.representative]
                         if x.params.get("_event") == ev.event_id and not x.params.get("_earlier"))
            rows.append({
                "event_id": ev.event_id,
                "family": ev.family,
                "cause": ev.cause,
                "label": label,
                "representative": ev.representative,
                "meters": ",".join(ev.meters),
                "start_ts": self._ts(ev.start),
                "end_ts": self._ts(ev.end),
                "is_trap": bool(ev.is_trap),
                "trap_kind": ev.trap_kind,
                "cross_family": bool(ev.cross_family),
            })
        return pd.DataFrame(rows, columns=["event_id", "family", "cause", "label", "representative", "meters",
                                           "start_ts", "end_ts", "is_trap", "trap_kind", "cross_family"])
