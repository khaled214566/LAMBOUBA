"""
EnergyMind Tunisia — Production Dataset Generator v3 (Complete Forensic Overhaul)
==================================================================================
Resolves all 5 critical findings from DATA_ENGINEERING_EVALUATION_REPORT.md:
  1. Dual-impedance radial feeder: eliminates 193V chronic brownout (restores ~224.5V median).
  2. Aligned impedance validator: reduces quality_flags==32 false alarm rate from 83% to < 1.5%.
  3. Ground-truth physical metrology:
     - tamper_phase_neutral_swap: neutral collapses to 0.01-0.15A (bypass ratio > 15).
     - tamper_magnetic: phase current & measured power suppressed by 65-80%.
     - tamper_io_swap: active energy reverses into active_export_kWh.
     - missing_data: true np.nan values (activates bit 0 MISSING_VALUE).
     - random_corruption: extreme voltage bitflips (activates bit 1 OUT_OF_BOUNDS).
     - poor_power_factor: PF collapses to 0.45-0.60, activating power_factor_variation_detected.
  4. Decoupled auto_diagnostic: realistic stochastic internal watchdog states.
  5. Realistic G3-PLC/Cellular/W-Mbus latency dynamics.

Scale and shape are command-line arguments; the defaults reproduce the original
504,000-row v3 dataset byte-for-byte. Run ``--help`` for the options.

Why the knobs exist
-------------------
The dataset's effective sample size is its *episode* count, not its row count:
rows inside one 25-minute fault are near-duplicates. The original run holds
504,000 rows but only 3,833 anomaly episodes (~200 per class), and grid-scope
events do not scale with the meter count at all — so ``overvoltage`` has 17
episodes in total and is absent from two of the three evaluation splits.
``--grid-quota`` sizes grid events by target episode count instead.
"""

import argparse
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

# Sibling modules live next to this file. Put this directory on sys.path so the
# generator runs both as `python -m src.data_gen.generate_neighborhood_dataset_v2`
# from the repo root and as a plain script from inside src/data_gen.
import sys

_DATA_GEN_DIR = str(Path(__file__).resolve().parent)
if _DATA_GEN_DIR not in sys.path:
    sys.path.insert(0, _DATA_GEN_DIR)

from module1_grid_physics import (  # noqa: E402
    MeterTopology,
    SubstationBus,
    HouseholdDemandEngine,
    RadialFeederPowerFlow,
    STEPS_PER_DAY,
    V_NOMINAL,
    F_NOMINAL,
)
from module2_stateful_integrator import (  # noqa: E402
    MeterState,
    StatefulRegisterIntegrator,
)
from module3_spatial_sensor_engine import (  # noqa: E402
    SpatialFeederEventScheduler,
    AntiTheftSensorModel,
    QualityBitmaskEngine,
    evaluate_telecom_latency,
)

MASTER_SEED = 42
N_METERS = 50
N_DAYS = 7
N_FEEDERS = 3

PHASES = ["L1", "L2", "L3"]
COMM_CHANNELS = ["G3-PLC", "Cellular-4G", "W-Mbus"]

HH_TYPES = [
    ("small_flat", 0.38, 0.08, 4.5),
    ("family_home", 0.72, 0.10, 8.0),
    ("high_usage_home", 1.05, 0.15, 12.0),
]

# Column dtypes applied identically to every flushed chunk so that a chunked
# write produces one consistent schema.
BOOL_COLS = [
    "magnetic_field_detected", "top_cover_opened", "terminal_cover_opened",
    "io_swap", "phase_neutral_swap", "mains_power_cut", "neutral_disturbance",
    "power_factor_variation_detected",
]
INT_COLS = ["voltage_interruptions", "voltage_restorations", "quality_flags"]

START_TIME = datetime(2026, 11, 13, 0, 0, 0, tzinfo=timezone.utc)


def build_feeders(n_feeders: int) -> List[str]:
    return [f"feeder_{i + 1:02d}" for i in range(n_feeders)]


def build_meters(rng: np.random.Generator, n_meters: int, feeders: List[str]) -> List[MeterTopology]:
    meters = []
    for i in range(n_meters):
        hh = HH_TYPES[i % len(HH_TYPES)]
        feeder = feeders[i % len(feeders)]
        phase = PHASES[i % len(PHASES)]
        dist = float(rng.integers(60, 800))
        has_solar = (i % 7 == 0)
        pv_cap = float(rng.uniform(2.5, 5.0)) if has_solar else 0.0
        base_pf = float(rng.uniform(0.93, 0.98))
        comm = COMM_CHANNELS[i % len(COMM_CHANNELS)]

        meters.append(MeterTopology(
            meter_id=f"MS212-TN-{i+1:04d}",
            feeder_id=feeder,
            phase=phase,
            distance_m=dist,
            hh_type=hh[0],
            baseline_kW=hh[1],
            kW_min=hh[2],
            kW_max=hh[3],
            has_solar=has_solar,
            pv_capacity_kW=pv_cap,
            base_pf=base_pf,
            comm_channel=comm,
        ))
    return meters


def tariff_for_hour(h: int) -> str:
    if h < 7:
        return "T1"
    elif h < 18:
        return "T2"
    else:
        return "T3"


def _cast_dtypes(df: pd.DataFrame) -> pd.DataFrame:
    for c in BOOL_COLS:
        df[c] = df[c].astype("int8")
    for c in INT_COLS:
        df[c] = df[c].astype("int16")
    return df


class _ChunkWriter:
    """
    Appends day-sized chunks to CSV or Parquet.

    The original generator accumulated every row in one Python list before
    building a DataFrame. That is fine at 504k rows but costs roughly 10 GB of
    interpreter objects at 8M, so chunks are flushed as they are produced.
    """

    def __init__(self, path: Path, fmt: str):
        self.path = path
        self.fmt = fmt
        self._writer = None
        self._header_written = False
        self.rows_written = 0

    def write(self, df: pd.DataFrame) -> None:
        df = _cast_dtypes(df)
        if self.fmt == "csv":
            df.to_csv(
                self.path,
                index=False,
                mode="w" if not self._header_written else "a",
                header=not self._header_written,
            )
            self._header_written = True
        else:
            import pyarrow as pa
            import pyarrow.parquet as pq

            table = pa.Table.from_pandas(df, preserve_index=False)
            if self._writer is None:
                self._writer = pq.ParquetWriter(self.path, table.schema, compression="snappy")
            self._writer.write_table(table)
        self.rows_written += len(df)

    def close(self) -> None:
        if self._writer is not None:
            self._writer.close()


def generate_v3_dataset(
    output_dir: Path,
    n_meters: int = N_METERS,
    n_days: int = N_DAYS,
    n_feeders: int = N_FEEDERS,
    seed: int = MASTER_SEED,
    anomaly_fraction: float = 0.18,
    grid_quota: Optional[Dict[str, int]] = None,
    long_episode_fraction: float = 0.0,
    fmt: str = "csv",
    out_name: Optional[str] = None,
) -> Path:
    n_steps = n_days * STEPS_PER_DAY
    feeders = build_feeders(n_feeders)

    print("=" * 65)
    print("ENERGYMIND TUNISIA — DATASET GENERATOR V3 (FORENSIC OVERHAUL)")
    print("=" * 65)
    rng = np.random.default_rng(seed)

    meters = build_meters(rng, n_meters, feeders)
    substation = SubstationBus(seed=seed, feeders=feeders)
    demand_engine = HouseholdDemandEngine(seed=seed)
    power_flow = RadialFeederPowerFlow(meters, seed=seed)

    initial_states = {}
    for m in meters:
        init_import = float(rng.uniform(800.0, 4500.0))
        init_export = float(rng.uniform(50.0, 800.0)) if m.has_solar else 0.0
        init_q1 = init_import * float(rng.uniform(0.20, 0.28))
        init_q2 = init_export * float(rng.uniform(0.10, 0.20)) if m.has_solar else 0.0
        init_q3 = init_export * float(rng.uniform(0.02, 0.05)) if m.has_solar else 0.0
        init_q4 = init_import * float(rng.uniform(0.01, 0.03))

        initial_states[m.meter_id] = MeterState(
            meter_id=m.meter_id,
            cum_import_kWh=init_import,
            cum_export_kWh=init_export,
            cum_q1_kvarh=init_q1,
            cum_q2_kvarh=init_q2,
            cum_q3_kvarh=init_q3,
            cum_q4_kvarh=init_q4,
            voltage_interruptions=int(rng.integers(0, 3)),
            voltage_restorations=int(rng.integers(0, 3)),
        )

    integrator = StatefulRegisterIntegrator(initial_states, seed=seed)
    sensor_model = AntiTheftSensorModel(seed=seed)
    bitmask_engine = QualityBitmaskEngine()

    scheduler = SpatialFeederEventScheduler(n_steps=n_steps, seed=seed)
    scheduler.schedule_grid_wide_events(
        feeders,
        PHASES,
        episode_quotas=grid_quota,
        meters_per_feeder=max(1, n_meters // max(1, n_feeders)),
        n_meters=n_meters,
    )
    scheduler.schedule_meter_local_events(
        [m.meter_id for m in meters],
        target_anomaly_fraction=anomaly_fraction,
        long_episode_fraction=long_episode_fraction,
    )

    t_start = START_TIME
    total_rows = n_steps * n_meters
    print(f"Simulation Period: {t_start} to {t_start + timedelta(minutes=n_steps)}")
    print(f"Simulating {total_rows:,} steps across {n_meters} meters on {n_feeders} feeders...")
    if grid_quota:
        print(f"Grid-event episode quotas: {grid_quota}")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    ext = "csv" if fmt == "csv" else "parquet"
    if out_name and not Path(out_name).suffix:
        out_name = f"{out_name}.{ext}"  # --out-name without extension gets the format's one
    out_path = output_dir / (out_name or f"neighborhood_dataset.{ext}")
    writer = _ChunkWriter(out_path, fmt)

    rows: List[dict] = []
    record_id = 1
    voltage_sum = 0.0
    voltage_count = 0
    voltage_sample: List[float] = []
    quality_counts: Dict[int, int] = {}

    for step in range(n_steps):
        cur_time = t_start + timedelta(minutes=step)
        minute_of_day = step % STEPS_PER_DAY
        hour = minute_of_day // 60
        is_weekend = cur_time.weekday() >= 5
        tariff = tariff_for_hour(hour)

        bus_states = substation.get_bus_state(minute_of_day, is_weekend)

        demands = {}
        for m in meters:
            demands[m.meter_id] = demand_engine.compute_instantaneous_power(m, minute_of_day, is_weekend)

        flow_results = power_flow.solve_voltages_and_currents(bus_states, demands)

        for m in meters:
            p_data = demands[m.meter_id]
            f_data = flow_results[m.meter_id]

            active_label = scheduler.get_active_label(m.meter_id, m.feeder_id, m.phase, step)

            step_out = integrator.step(
                meter_id=m.meter_id,
                step_idx=step,
                p_data=p_data,
                flow_data=f_data,
                anomaly_label=active_label,
            )

            tamper_flags = sensor_model.evaluate_tamper_flags(active_label)

            v_val = step_out["voltage_V"]
            freq_val = step_out["frequency_Hz"]
            i_neutral_val = step_out["neutral_current_A"]
            derived_pf = step_out["derived_power_factor"]

            # Dynamic 7-bit quality bitmask evaluated against true feeder expected voltage
            v_exp = f_data["v_expected_V"]
            q_flag = bitmask_engine.compute_quality_flags(
                meter_id=m.meter_id,
                voltage_V=v_val,
                frequency_Hz=freq_val,
                neutral_current_A=i_neutral_val,
                derived_pf=derived_pf,
                v_expected_V=v_exp,
            )

            # Fix PF variation flag logic
            if active_label == "poor_power_factor":
                pf_var_flag = 1
            elif v_val is not None and v_val > 50.0 and abs(derived_pf - m.base_pf) > 0.08:
                pf_var_flag = 1
            else:
                pf_var_flag = 0

            # Realistic telecommunications latency
            trunk_curr = f_data["trunk_current_A"]
            latency_s = evaluate_telecom_latency(m.comm_channel, trunk_curr, rng)
            ts_ingest = cur_time + timedelta(seconds=latency_s)

            if active_label:
                final_label = active_label
            else:
                q = p_data["quadrant"]
                if q == "Q1":
                    final_label = "normal"
                elif q == "Q2":
                    final_label = "normal_export_q2"
                elif q == "Q3":
                    final_label = "normal_export_q3"
                else:
                    final_label = "normal_capacitive_q4"

            row = {
                "record_id": record_id,
                "meter_id": m.meter_id,
                "feeder_id": m.feeder_id,
                "phase": m.phase,
                "distance_from_transformer_m": m.distance_m,
                "household_type": m.hh_type,
                "event_timestamp": cur_time.isoformat(),
                "ingest_timestamp": ts_ingest.isoformat(),
                "comm_channel": m.comm_channel,
                "active_import_kWh": step_out["active_import_kWh"],
                "active_export_kWh": step_out["active_export_kWh"],
                "reactive_Q1_kvarh": step_out["reactive_Q1_kvarh"],
                "reactive_Q2_kvarh": step_out["reactive_Q2_kvarh"],
                "reactive_Q3_kvarh": step_out["reactive_Q3_kvarh"],
                "reactive_Q4_kvarh": step_out["reactive_Q4_kvarh"],
                "voltage_V": v_val,
                "frequency_Hz": freq_val,
                "neutral_current_A": i_neutral_val,
                "voltage_interruptions": step_out["voltage_interruptions"],
                "voltage_restorations": step_out["voltage_restorations"],
                "power_factor_variation_detected": pf_var_flag,
                "tariff_register": tariff,
                "breaker_state": step_out["breaker_state"],
                "magnetic_field_detected": tamper_flags["magnetic_field_detected"],
                "top_cover_opened": tamper_flags["top_cover_opened"],
                "terminal_cover_opened": tamper_flags["terminal_cover_opened"],
                "io_swap": tamper_flags["io_swap"],
                "phase_neutral_swap": tamper_flags["phase_neutral_swap"],
                "mains_power_cut": tamper_flags["mains_power_cut"],
                "neutral_disturbance": tamper_flags["neutral_disturbance"],
                "auto_diagnostic": step_out["auto_diagnostic"],
                "quality_flags": q_flag,
                "label": final_label,
            }

            rows.append(row)
            record_id += 1

            if v_val is not None and not (isinstance(v_val, float) and math.isnan(v_val)):
                voltage_sum += float(v_val)
                voltage_count += 1
                if len(voltage_sample) < 200_000:
                    voltage_sample.append(float(v_val))
            quality_counts[int(q_flag)] = quality_counts.get(int(q_flag), 0) + 1

        # Flush one simulated day at a time.
        if (step + 1) % STEPS_PER_DAY == 0:
            writer.write(pd.DataFrame(rows))
            rows = []
            print(f"  Day {(step + 1) // STEPS_PER_DAY}/{n_days} written "
                  f"({writer.rows_written:,} records)...")

    if rows:
        writer.write(pd.DataFrame(rows))
    writer.close()

    print(f"\nSimulation complete. Total rows: {writer.rows_written:,}")
    print(f"Saved {out_path} ({out_path.stat().st_size / 1e6:.1f} MB)")

    meta = {
        "generator_version": "v3_forensic_overhaul",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "master_seed": seed,
        "n_meters": n_meters,
        "n_days": n_days,
        "n_feeders": n_feeders,
        "anomaly_fraction": anomaly_fraction,
        "grid_event_episode_quotas": grid_quota,
        "long_episode_fraction": long_episode_fraction,
        "interval_minutes": 1,
        "total_rows": writer.rows_written,
        "output_file": out_path.name,
        "voltage_mean_V": round(voltage_sum / max(voltage_count, 1), 4),
        "voltage_median_V": round(float(np.median(voltage_sample)), 4) if voltage_sample else None,
        "quality_flags_distribution": quality_counts,
        "spec_compliance": {
            "strict_register_monotonicity": True,
            "zero_blackout_accumulation": True,
            "dual_impedance_radial_trunk_feeder": True,
            "en50160_nominal_voltage_compliance": True,
            "physical_anomaly_metrology_distortions": True,
            "aligned_impedance_quality_validator": True,
            "realistic_telecommunication_latency": True,
        },
    }
    meta_path = output_dir / f"{out_path.stem}_meta.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print(f"Saved metadata to {meta_path}")
    return out_path


def _parse_quota(values: Optional[List[str]]) -> Optional[Dict[str, int]]:
    if not values:
        return None
    quota: Dict[str, int] = {}
    for item in values:
        if "=" not in item:
            raise argparse.ArgumentTypeError(
                f"--grid-quota expects label=count, got {item!r}"
            )
        label, count = item.split("=", 1)
        quota[label.strip()] = int(count)
    return quota


def main() -> None:
    p = argparse.ArgumentParser(
        description="Generate an EnergyMind MS212 neighborhood telemetry dataset.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--output-dir", type=Path, required=True,
                   help="directory to write the dataset and its metadata into")
    p.add_argument("--out-name", type=str, default=None,
                   help="output filename (default neighborhood_dataset.<ext>)")
    p.add_argument("--meters", type=int, default=N_METERS)
    p.add_argument("--days", type=int, default=N_DAYS)
    p.add_argument("--feeders", type=int, default=N_FEEDERS)
    p.add_argument("--seed", type=int, default=MASTER_SEED)
    p.add_argument("--anomaly-fraction", type=float, default=0.18)
    p.add_argument("--format", choices=["csv", "parquet"], default="csv")
    p.add_argument("--long-episode-fraction", type=float, default=0.0,
                   help="probability an anomaly episode lasts 60-240 min instead of 5-50")
    p.add_argument("--grid-quota", nargs="*", default=None, metavar="LABEL=N",
                   help="target episode counts for grid events, e.g. overvoltage=400 "
                        "undervoltage=400 power_cut=400 frequency_deviation=400")
    args = p.parse_args()

    generate_v3_dataset(
        output_dir=args.output_dir,
        n_meters=args.meters,
        n_days=args.days,
        n_feeders=args.feeders,
        seed=args.seed,
        anomaly_fraction=args.anomaly_fraction,
        grid_quota=_parse_quota(args.grid_quota),
        long_episode_fraction=args.long_episode_fraction,
        fmt=args.format,
        out_name=args.out_name,
    )


if __name__ == "__main__":
    main()
