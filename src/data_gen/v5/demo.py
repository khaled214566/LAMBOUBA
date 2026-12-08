"""
EnergyMind — 3-minute demo dataset
==================================
Same physics, topology (seed 42, 200 meters) and file set as v5, but the
anomalies follow a script instead of a training budget:

* days 1–2 are history: no scripted anomaly, so the detector's causal EWMA warms up
  and the investigator has records to read;
* the replay starts on day 3 at 06:00. Its first three hours (three minutes at 60×) hold
  six anomalies, about 30 minutes apart, two of them on the grid side;
* after that comes the catalogue: every anomaly class and, where the run allows it, one
  event per root cause, spaced so that a jump lands on one anomaly at a time.

The v5 cause placers are reused unchanged. A placement is kept only if every
episode it creates lies inside its window (rejection), so the causes keep their
own clues: maintenance records, head effects, precursors, weather.

    python -m src.data_gen.v5.demo            # writes data/demo/
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from src.data.config import PROJECT_ROOT
from src.data_gen.v5.causes import CAUSES
from src.data_gen.v5.scheduler import START_TS, CauseScheduler, Schedule, _NoRoom

DEMO_DIR = PROJECT_ROOT / "data" / "demo"
N_DAYS = 5
REPLAY_START = 2 * 1440 + 6 * 60          # day 3, 06:00
LIVE_MINUTES = 180                         # three minutes at 60×
CATALOGUE_START = REPLAY_START + LIVE_MINUTES + 30
GAP = 30                                   # quiet minutes between two catalogue anomalies
MAX_SPAN = 240                             # a catalogue anomaly lasts at most this long

#: (kind, name, window start, window end, want / start slack) in minutes after REPLAY_START.
#: ``cause`` items run a v5 cause placer; ``label`` items inject that class on one meter.
LIVE_SCRIPT: Tuple[Tuple[str, str, int, int, Dict[str, Any]], ...] = (
    ("cause", "genuine_magnet_fraud", 6, 28, {}),
    ("label", "overcurrent", 36, 52, {}),
    ("cause", "feeder_breaker_trip", 62, 88, {}),
    ("cause", "bad_calibration_after_swap", 95, 122, {"slack": 60}),
    ("label", "tamper_phase_neutral_swap", 128, 146, {}),
    ("cause", "tap_misset", 152, 178, {"want": "overvoltage"}),
)

#: Causes that need weather, several meters or long spans go first, while the catalogue is empty.
CATALOGUE_CAUSES: Tuple[Tuple[str, Optional[str]], ...] = (
    ("surge_damage", None), ("water_ingress", None), ("heat_stress", None), ("feeder_overload", None),
    ("light_load_night", None), ("plc_noise", None), ("firmware_regression", None),
    ("batch_calibration", None), ("bad_batch", None), ("repeat_offender", None),
    ("substation_outage", None), ("upstream_supply", "undervoltage"), ("end_of_life", None),
    ("floating_neutral", None), ("cable_fault", None), ("planned_outage", None),
    ("customer_disconnection", None), ("dcu_failure", None), ("gprs_outage", None),
    ("comms_module_fault", None), ("sensor_ageing", "meter_drift"), ("loose_terminal", None),
    ("external_field_false_alarm", None), ("device_sensor_glitch", None), ("tap_misset", "undervoltage"),
    ("feeder_breaker_trip", None), ("genuine_magnet_fraud", None), ("bad_calibration_after_swap", None),
)
CATALOGUE_LABELS: Tuple[str, ...] = (
    "tamper_io_swap", "tamper_top_cover", "tamper_terminal_cover", "tamper_multiple", "neutral_disturbance",
    "neutral_current_imbalance", "poor_power_factor", "energy_power_mismatch", "random_corruption",
)


class DemoScheduler(CauseScheduler):
    """Places the demo script with the v5 cause placers."""

    def __init__(self, topo, weather, n_steps: int, seed: int = 42, start: pd.Timestamp = START_TS):
        super().__init__(topo, weather, n_steps, seed=seed, start=start)
        self._win: Optional[Tuple[int, int]] = None
        self.busy: List[Tuple[int, int]] = []
        self.plan: List[Dict[str, Any]] = []
        self.skipped: List[str] = []

    # ── window-aware timing helpers ──────────────────────────────────────────
    def _start(self, dur: int, lo: int = 0) -> int:
        if self._win is None:
            return super()._start(dur, lo)
        a, b = max(self._win[0], lo), self._win[1] - dur
        if b <= a:
            raise _NoRoom
        return int(self.rng.integers(a, b))

    def _hour_window(self, hours_of_day: Sequence[int], dur: int) -> int:
        if self._win is None:
            return super()._hour_window(hours_of_day, dur)
        a, b = self._win
        days = list(range(a // 1440, min(self.n_steps, b) // 1440 + 1))
        d, h = int(self._pick(days)), int(self._pick(list(hours_of_day)))
        s = d * 1440 + h * 60 + int(self.rng.integers(0, 60))
        if s < a or s + dur > b:
            raise _NoRoom
        return s

    # ── placement ────────────────────────────────────────────────────────────
    def _new_episodes(self, before: Dict[str, int]) -> List[Tuple[str, Any]]:
        return [(m, x) for m, eps in self.ep.items() for x in eps[before[m]:]]

    def _try(self, fn, a: int, b: int, start_lo: int, tries: int, catalogue: bool) -> Optional[Tuple[int, int, Any]]:
        self._win = (start_lo, b)
        try:
            for _ in range(tries):
                snap = self._snapshot()
                try:
                    ev = fn()
                except _NoRoom:
                    self._restore(snap)
                    continue
                new = self._new_episodes(snap[0])
                shown = [x for _, x in new if x.end > REPLAY_START]
                ok = bool(shown) and all(a <= x.start and x.end <= b for x in shown) \
                    and all(x.end <= REPLAY_START for _, x in new if x not in shown)
                if ok and catalogue:
                    s, e = min(x.start for x in shown), max(x.end for x in shown)
                    ok = e - s <= MAX_SPAN and all(e + GAP <= bs or s >= be + GAP for bs, be in self.busy)
                if ok:
                    return min(x.start for x in shown), max(x.end for x in shown), ev
                self._restore(snap)
            return None
        finally:
            self._win = None

    def _cause_fn(self, cause: str, want: Optional[str]):
        fn = getattr(self, f"_{cause}")

        def run():
            ev = fn(None, want) if want is not None else fn(None)
            self._commit(ev)
            return ev
        return run

    def _label_fn(self, label: str, lo: int = 12, hi: int = 25):
        def run():
            m = self._pick(self.meter_ids)
            dur = int(self.rng.integers(lo, hi))
            s = self._start(dur)
            if not self._free(m, s, s + dur, 0):
                raise _NoRoom
            self._add(m, s, s + dur, label, None, 0)
            return m
        return run

    def _frequency_fn(self):
        def run():
            dur = int(self.rng.integers(12, 20))
            s = self._start(dur)
            if not self._all_free(self.meter_ids, s, s + dur, 2):
                raise _NoRoom
            self.grid_events.append((s, s + dur, "frequency_deviation", "GRID", "ALL"))
            for m in self.meter_ids:
                self._add(m, s, s + dur, "frequency_deviation", None, 2)
            return "ALL"
        return run

    def _record(self, part: str, kind: str, name: str, placed: Tuple[int, int, Any]) -> None:
        s, e, ev = placed
        self.busy.append((s, e))
        entry = {"part": part, "kind": kind, "name": name, "start_step": s, "end_step": e,
                 "start": self._ts(s), "end": self._ts(e)}
        if kind == "cause":
            entry.update(event_id=ev.event_id, representative=ev.representative, meters=len(ev.meters))
        else:
            entry["meter"] = ev
        self.plan.append(entry)

    def schedule(self, *_: Any, **__: Any) -> Schedule:
        self._reset()
        for kind, name, a, b, opts in LIVE_SCRIPT:
            fn = self._cause_fn(name, opts.get("want")) if kind == "cause" else self._label_fn(name, 12, b - a - 2)
            lo = REPLAY_START + a - opts.get("slack", 0)
            placed = self._try(fn, REPLAY_START + a, REPLAY_START + b, lo, tries=4000, catalogue=False)
            if placed is None:
                raise RuntimeError(f"Could not place live demo anomaly {name!r} in its window")
            self._record("live", kind, name, placed)
        self.busy = [(REPLAY_START, REPLAY_START + LIVE_MINUTES)]

        end = self.n_steps - 15
        items: List[Tuple[str, str, Any]] = [("cause", c, self._cause_fn(c, w)) for c, w in CATALOGUE_CAUSES]
        items += [("label", lab, self._label_fn(lab)) for lab in CATALOGUE_LABELS]
        items.append(("label", "frequency_deviation", self._frequency_fn()))
        for kind, name, fn in items:
            placed = self._try(fn, CATALOGUE_START, end, CATALOGUE_START, tries=3000, catalogue=True)
            if placed is None:
                self.skipped.append(name)
                continue
            self._record("catalogue", kind, name, placed)
        self.plan.sort(key=lambda p: p["start_step"])
        return self._finalize()


def generate_demo(output_dir: Path = DEMO_DIR, seed: int = 42, verbose: bool = True) -> Dict[str, Any]:
    from src.data_gen.v5.generate import generate_v5

    holder: Dict[str, DemoScheduler] = {}

    def factory(topo, weather, n_steps, sd):
        holder["s"] = DemoScheduler(topo, weather, n_steps, seed=sd)
        return holder["s"]

    output_dir = Path(output_dir)
    generate_v5(output_dir, seed=seed, n_days=N_DAYS, verbose=verbose, scheduler_factory=factory)
    sched = holder["s"]
    meta = {
        "replay_start": sched._ts(REPLAY_START), "live_end": sched._ts(REPLAY_START + LIVE_MINUTES),
        "catalogue_start": sched._ts(CATALOGUE_START), "n_days": N_DAYS, "seed": seed,
        "plan": sched.plan, "skipped": sched.skipped,
    }
    (output_dir / "demo_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--output-dir", type=Path, default=DEMO_DIR)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    meta = generate_demo(args.output_dir, args.seed)
    for p in meta["plan"]:
        print(f"{p['part']:9s} {p['start'][5:16]} -> {p['end'][11:16]}  {p['kind']:5s} {p['name']}")
    print("skipped:", ", ".join(meta["skipped"]) or "none")


if __name__ == "__main__":
    main()
