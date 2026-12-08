"""
EnergyMind v5 — dataset generator
=================================
Same minute-by-minute physics as v4 (``generate_neighborhood_dataset_v2``), but
the anomalies come from hidden root causes (``scheduler.CauseScheduler``). It
writes one file per data source::

    data/v5/telemetry.parquet          meter × minute (v4 schema + substation/segment/DCU ids)
    data/v5/feeder_head.parquet        feeder × minute
    data/v5/substation.parquet         substation × minute
    data/v5/assets.parquet             meter
    data/v5/customers.parquet          meter
    data/v5/maintenance_log.parquet    event
    data/v5/dcu_log.parquet            event
    data/v5/weather.parquet            hour
    data/v5/answer_key/root_causes.parquet   the only file that names causes
    data/v5/v5_meta.json

Usage::

    python -m src.data_gen.v5.generate --output-dir data/v5
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

_DATA_GEN_DIR = str(Path(__file__).resolve().parents[1])
if _DATA_GEN_DIR not in sys.path:
    sys.path.insert(0, _DATA_GEN_DIR)

from generate_neighborhood_dataset_v2 import _cast_dtypes, tariff_for_hour  # noqa: E402
from module1_grid_physics import (  # noqa: E402
    STEPS_PER_DAY,
    HouseholdDemandEngine,
    RadialFeederPowerFlow,
    SubstationBus,
)
from module2_stateful_integrator import MeterState  # noqa: E402
from module3_spatial_sensor_engine import QualityBitmaskEngine, evaluate_telecom_latency  # noqa: E402

from src.data_gen.v5 import knobs  # noqa: E402
from src.data_gen.v5.context import make_weather  # noqa: E402
from src.data_gen.v5.physics import LatchedSensorModel, V5Integrator  # noqa: E402
from src.data_gen.v5.scheduler import START_TS, CauseScheduler  # noqa: E402
from src.data_gen.v5.topology import Topology, assets_frame, build_topology, customers_frame  # noqa: E402

GENERATOR_VERSION = "v5_root_causes"


def _write_table(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), path, compression="snappy")


class _Writer:
    """Appends day-sized chunks to one Parquet file with a fixed schema."""

    def __init__(self, path: Path, cast=None):
        self.path, self.cast, self._w, self.rows = path, cast, None, 0

    def write(self, df: pd.DataFrame) -> None:
        if self.cast is not None:
            df = self.cast(df)
        table = pa.Table.from_pandas(df, preserve_index=False)
        if self._w is None:
            self._w = pq.ParquetWriter(self.path, table.schema, compression="snappy")
        else:
            table = table.cast(self._w.schema)
        self._w.write_table(table)
        self.rows += len(df)

    def close(self) -> None:
        if self._w is not None:
            self._w.close()


def _effect_arrays(topo: Topology, sched, n_steps: int) -> Dict[str, Dict[str, np.ndarray]]:
    """Per-step head and substation effects, as arrays."""
    feeders, subs = topo.feeders, list(topo.substations)
    arr = {
        "v_offset": {f: np.zeros(n_steps) for f in feeders},
        "tap": {f: np.zeros(n_steps) for f in feeders},
        "current_spike": {f: np.zeros(n_steps) for f in feeders},
        "breaker_open": {f: np.zeros(n_steps, bool) for f in feeders},
        "mv_offset": {s: np.zeros(n_steps) for s in subs},
        "kw_zero": {s: np.zeros(n_steps, bool) for s in subs},
    }
    for h in sched.head_effects:
        a, b = max(0, h.start), min(n_steps, h.end)
        if a >= b:
            continue
        target = arr[h.kind][h.target]
        if target.dtype == bool:
            target[a:b] = True
        elif h.kind == "tap":
            target[a:b] = h.value
        else:
            target[a:b] += h.value
    return arr


def generate_v5(
    output_dir: Path,
    seed: int = 42,
    n_meters: int = 200,
    n_days: int = 14,
    anomaly_fraction: float = 0.18,
    long_episode_fraction: float = 0.25,
    grid_quota: Optional[Dict[str, int]] = None,
    verbose: bool = False,
    scheduler_factory=None,
) -> Dict[str, Path]:
    """``scheduler_factory(topo, weather, n_steps, seed)`` replaces the budget scheduler (the demo uses it)."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    n_steps = n_days * STEPS_PER_DAY

    topo = build_topology(seed=seed, n_meters=n_meters)
    weather = make_weather(seed, n_days, START_TS)
    factory = scheduler_factory or (lambda t, w, n, sd: CauseScheduler(t, w, n, seed=sd))
    scheduler = factory(topo, weather, n_steps, seed)
    sched = scheduler.schedule(anomaly_fraction, long_episode_fraction, grid_quota)
    effects = _effect_arrays(topo, sched, n_steps)

    meters = topo.meters
    feeders = topo.feeders
    sub_of = {f: s for s, fs in topo.substations.items() for f in fs}
    rng = np.random.default_rng(seed)
    bus = SubstationBus(seed=seed, feeders=feeders)
    demand_engine = HouseholdDemandEngine(seed=seed)
    power_flow = RadialFeederPowerFlow(meters, seed=seed)
    first_of_phase = {key: group[0].meter_id for key, group in power_flow.feeder_groups.items()}

    states = {}
    for m in meters:
        imp = float(rng.uniform(800.0, 4500.0))
        exp = float(rng.uniform(50.0, 800.0)) if m.has_solar else 0.0
        states[m.meter_id] = MeterState(
            meter_id=m.meter_id, cum_import_kWh=imp, cum_export_kWh=exp,
            cum_q1_kvarh=imp * float(rng.uniform(0.20, 0.28)),
            cum_q2_kvarh=exp * float(rng.uniform(0.10, 0.20)) if m.has_solar else 0.0,
            cum_q3_kvarh=exp * float(rng.uniform(0.02, 0.05)) if m.has_solar else 0.0,
            cum_q4_kvarh=imp * float(rng.uniform(0.01, 0.03)),
            voltage_interruptions=int(rng.integers(0, 3)),
            voltage_restorations=int(rng.integers(0, 3)),
        )
    integrator = V5Integrator(states, seed=seed)
    sensors = LatchedSensorModel(seed=seed)
    bitmask = QualityBitmaskEngine()
    noise = np.random.default_rng(seed + 505)

    precursor = {}
    for mid, wins in sched.precursors.items():
        a = np.zeros(n_steps)
        for s, e, r in wins:
            a[max(0, s):min(n_steps, e)] = np.maximum(a[max(0, s):min(n_steps, e)], r)
        precursor[mid] = a
    idx = {m.meter_id: scheduler.label_array(m.meter_id) for m in meters}
    eps = sched.meter_events

    paths = {name: output_dir / f"{name}.parquet" for name in
             ("telemetry", "feeder_head", "substation", "assets", "customers", "maintenance_log", "dcu_log", "weather")}
    w_tel = _Writer(paths["telemetry"], _cast_dtypes)
    w_head = _Writer(paths["feeder_head"])
    w_sub = _Writer(paths["substation"])
    rows: List[dict] = []
    head_rows: List[dict] = []
    sub_rows: List[dict] = []
    record_id = 1

    for step in range(n_steps):
        cur = START_TS.to_pydatetime() + timedelta(minutes=step)
        ts_iso = cur.isoformat()
        minute_of_day = step % STEPS_PER_DAY
        hour = minute_of_day // 60
        is_weekend = cur.weekday() >= 5
        tariff = tariff_for_hour(hour)

        bus_states = bus.get_bus_state(minute_of_day, is_weekend)
        for f in feeders:
            v, fr = bus_states[f]
            shift = (effects["v_offset"][f][step] + effects["tap"][f][step] * knobs.TAP_STEP_V
                     + effects["mv_offset"][sub_of[f]][step] / knobs.MV_NOMINAL_KV * 230.0)
            bus_states[f] = (round(v + shift, 2), fr)

        demands = {m.meter_id: demand_engine.compute_instantaneous_power(m, minute_of_day, is_weekend) for m in meters}
        flow = power_flow.solve_voltages_and_currents(bus_states, demands)
        delivered = {f: 0.0 for f in feeders}

        for m in meters:
            mid = m.meter_id
            i = int(idx[mid][step])
            ep = eps[mid][i] if i >= 0 else None
            label = ep.label if ep is not None else None
            p_data, f_data = demands[mid], flow[mid]
            out = integrator.step(mid, step, p_data, f_data, episode=ep,
                                  precursor_rate=float(precursor[mid][step]) if mid in precursor else 0.0)
            flags = sensors.evaluate_tamper_flags(label, dict(ep.params) if ep is not None else None)
            v_val, freq_val, i_n, pf = out["voltage_V"], out["frequency_Hz"], out["neutral_current_A"], out["derived_power_factor"]
            q_flag = bitmask.compute_quality_flags(mid, v_val, freq_val, i_n, pf, f_data["v_expected_V"])
            if label == "poor_power_factor":
                pf_flag = 1
            elif v_val is not None and v_val == v_val and v_val > 50.0 and abs(pf - m.base_pf) > 0.08:
                pf_flag = 1
            else:
                pf_flag = 0
            latency = evaluate_telecom_latency(m.comm_channel, f_data["trunk_current_A"], rng)
            if label:
                final = label
            else:
                final = {"Q1": "normal", "Q2": "normal_export_q2", "Q3": "normal_export_q3"}.get(
                    p_data["quadrant"], "normal_capacitive_q4")
            if label != "power_cut":
                delivered[m.feeder_id] += p_data["p_import_kW"]

            rows.append({
                "record_id": record_id, "meter_id": mid, "feeder_id": m.feeder_id,
                "substation_id": m.substation_id, "segment_id": m.segment_id, "dcu_id": m.dcu_id,
                "phase": m.phase, "distance_from_transformer_m": m.distance_m, "household_type": m.hh_type,
                "event_timestamp": ts_iso, "ingest_timestamp": (cur + timedelta(seconds=latency)).isoformat(),
                "comm_channel": m.comm_channel,
                "active_import_kWh": out["active_import_kWh"], "active_export_kWh": out["active_export_kWh"],
                "reactive_Q1_kvarh": out["reactive_Q1_kvarh"], "reactive_Q2_kvarh": out["reactive_Q2_kvarh"],
                "reactive_Q3_kvarh": out["reactive_Q3_kvarh"], "reactive_Q4_kvarh": out["reactive_Q4_kvarh"],
                "voltage_V": v_val, "frequency_Hz": freq_val, "neutral_current_A": i_n,
                "voltage_interruptions": out["voltage_interruptions"],
                "voltage_restorations": out["voltage_restorations"],
                "power_factor_variation_detected": pf_flag, "tariff_register": tariff,
                "breaker_state": out["breaker_state"], **flags,
                "auto_diagnostic": out["auto_diagnostic"], "quality_flags": q_flag, "label": final,
            })
            record_id += 1

        sub_kw = {s: 0.0 for s in topo.substations}
        for f in feeders:
            s = sub_of[f]
            open_ = bool(effects["breaker_open"][f][step]) or bool(effects["kw_zero"][s][step])
            current = sum(flow[first_of_phase[k]]["trunk_current_A"] for k in first_of_phase if k[0] == f)
            current += effects["current_spike"][f][step]
            head_v = 0.0 if effects["kw_zero"][s][step] else bus_states[f][0] + noise.normal(0, knobs.HEAD_VOLTAGE_SIGMA_V)
            kw = 0.0 if open_ else delivered[f]
            sub_kw[s] += kw
            head_rows.append({
                "feeder_id": f, "ts": ts_iso, "head_voltage_V": round(float(head_v), 1),
                "total_current_A": 0.0 if open_ and not effects["current_spike"][f][step] else round(float(current), 1),
                "delivered_kW": round(float(kw), 2), "breaker_state": "OPEN" if open_ else "CLOSED",
                "tap_position": int(effects["tap"][f][step]),
            })
        for s in topo.substations:
            dead = bool(effects["kw_zero"][s][step])
            mv = 0.0 if dead else knobs.MV_NOMINAL_KV + effects["mv_offset"][s][step] + noise.normal(0, knobs.MV_SIGMA_KV)
            sub_rows.append({"substation_id": s, "ts": ts_iso, "mv_voltage_kV": round(float(mv), 2),
                             "tap_position": 0, "total_kW": round(float(sub_kw[s]), 2)})

        if (step + 1) % STEPS_PER_DAY == 0 or step == n_steps - 1:
            w_tel.write(pd.DataFrame(rows))
            w_head.write(pd.DataFrame(head_rows))
            w_sub.write(pd.DataFrame(sub_rows))
            rows, head_rows, sub_rows = [], [], []
            if verbose:
                print(f"  day {(step + 1) // STEPS_PER_DAY}/{n_days}: {w_tel.rows:,} telemetry rows", flush=True)
    for w in (w_tel, w_head, w_sub):
        w.close()

    _write_table(assets_frame(topo), paths["assets"])
    _write_table(customers_frame(topo), paths["customers"])
    public = lambda recs: [{k: v for k, v in r.items() if not k.startswith("_")} for r in recs]  # noqa: E731
    _write_table(pd.DataFrame(public(sched.maintenance), columns=["ts", "asset_kind", "asset_id", "action"]),
                 paths["maintenance_log"])
    _write_table(pd.DataFrame(public(sched.dcu_log), columns=["ts", "dcu_id", "event", "value"]), paths["dcu_log"])
    _write_table(weather, paths["weather"])
    key = scheduler.answer_key()
    paths["answer_key"] = output_dir / "answer_key" / "root_causes.parquet"
    _write_table(key, paths["answer_key"])

    label_eps = Counter()
    for m, lst in sched.meter_events.items():
        seen = set()
        for e in lst:
            k = (e.label, e.params.get("_event"), e.params.get("_burst_of", e.start))
            if k not in seen:
                seen.add(k)
                label_eps[e.label] += 1
    v4_ref = dict(scheduler.v4_local_counts)
    v4_ref.update({k: v for k, v in (grid_quota or {"overvoltage": 400, "undervoltage": 400,
                                                    "power_cut": 400, "frequency_deviation": 400}).items()})
    meta = {
        "generator_version": GENERATOR_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "master_seed": seed, "n_meters": n_meters, "n_days": n_days,
        "n_substations": len(topo.substations), "n_feeders": len(feeders),
        "n_segments": len(topo.segments), "n_dcus": len(topo.dcus),
        "anomaly_fraction": anomaly_fraction, "long_episode_fraction": long_episode_fraction,
        "total_rows": w_tel.rows,
        "label_episodes_vs_v4": {lab: {"v5": int(label_eps.get(lab, 0)), "v4_reference": int(v4_ref.get(lab, 0))}
                                 for lab in sorted(set(label_eps) | set(v4_ref))},
        "cause_event_counts": dict(sorted(Counter(key["cause"]).items())),
        "n_cause_events": int(len(key)),
        "trap_share": round(float(key["is_trap"].mean()), 4) if len(key) else 0.0,
        "trap_kinds": dict(sorted(Counter(key.loc[key["is_trap"], "trap_kind"]).items())),
        "cross_family_events": int(key["cross_family"].sum()),
        "cover_tamper_flags": "latched for the whole episode",
        "files": {k: str(p.relative_to(output_dir)).replace("\\", "/") for k, p in paths.items()},
    }
    (output_dir / "v5_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return paths


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate the EnergyMind v5 dataset (root-cause driven).")
    ap.add_argument("--output-dir", type=Path, default=Path("data/v5"))
    ap.add_argument("--meters", type=int, default=200)
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    paths = generate_v5(args.output_dir, seed=args.seed, n_meters=args.meters, n_days=args.days, verbose=True)
    print(json.dumps({k: str(v) for k, v in paths.items()}, indent=2))


if __name__ == "__main__":
    main()
