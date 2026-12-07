"""
EnergyMind v5 — grid topology
=============================
Two substations with six feeders each. Each feeder is cut into service-cable
segments of 3–6 houses, and meters that report over PLC or W-Mbus are grouped
under data concentrators (DCUs). Every meter also has asset and customer
records.

The v4 attributes (household type, phase, solar, comm channel) follow v4's
index rules, so the household mix stays the same as in v4. Everything is drawn
from one seeded generator in a fixed order.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

_DATA_GEN_DIR = str(Path(__file__).resolve().parents[1])
if _DATA_GEN_DIR not in sys.path:
    sys.path.insert(0, _DATA_GEN_DIR)

from module1_grid_physics import MeterTopology  # noqa: E402

START_DATE = date(2026, 11, 13)
PHASES = ["L1", "L2", "L3"]
COMM_CHANNELS = ["G3-PLC", "Cellular-4G", "W-Mbus"]
#: Meters on this channel talk straight to the head end ("GPRS"); the others go through a DCU.
DIRECT_CHANNEL = "Cellular-4G"
HH_TYPES = [
    ("small_flat", 0.38, 0.08, 4.5),
    ("family_home", 0.72, 0.10, 8.0),
    ("high_usage_home", 1.05, 0.15, 12.0),
]
MODELS = ["MS212-A", "MS212-B", "MS212-C"]
N_BATCHES = 10
FIRMWARE_BY_MODEL = {"MS212-A": "4.1", "MS212-B": "4.2", "MS212-C": "4.3"}


@dataclass
class MeterV5(MeterTopology):
    substation_id: str = ""
    segment_id: str = ""
    dcu_id: Optional[str] = None
    location: str = "indoor"
    model: str = ""
    batch_id: str = ""
    firmware: str = ""
    install_date: date = START_DATE
    contract: str = "no_PV"
    occupant_change: Optional[date] = None
    prior_fraud_cases: int = 0


@dataclass
class Topology:
    meters: List[MeterV5]
    substations: Dict[str, List[str]]
    segments: Dict[str, List[str]]
    dcus: Dict[str, List[str]]
    _by_id: Dict[str, MeterV5] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        self._by_id = {m.meter_id: m for m in self.meters}

    def meter(self, meter_id: str) -> MeterV5:
        return self._by_id[meter_id]

    def feeder_of(self, meter_id: str) -> str:
        return self._by_id[meter_id].feeder_id

    def substation_of_feeder(self, feeder_id: str) -> str:
        for s, fs in self.substations.items():
            if feeder_id in fs:
                return s
        raise KeyError(feeder_id)

    def segment_meters(self, segment_id: str) -> List[str]:
        return list(self.segments[segment_id])

    def feeder_meters(self, feeder_id: str) -> List[str]:
        """Meters of one feeder, ordered by distance from the substation."""
        ms = [m for m in self.meters if m.feeder_id == feeder_id]
        return [m.meter_id for m in sorted(ms, key=lambda m: (m.distance_m, m.meter_id))]

    @property
    def feeders(self) -> List[str]:
        return [f for fs in self.substations.values() for f in fs]


def _cut_runs(items: List[str], sizes_lo: int, sizes_hi: int, rng: np.random.Generator) -> List[List[str]]:
    """Cuts ``items`` into consecutive runs of ``sizes_lo``..``sizes_hi``; a short tail joins the previous run."""
    runs: List[List[str]] = []
    i = 0
    while i < len(items):
        size = int(rng.integers(sizes_lo, sizes_hi + 1))
        runs.append(items[i:i + size])
        i += size
    if len(runs) > 1 and len(runs[-1]) < sizes_lo:
        tail = runs.pop()
        # Spread the tail over the previous runs so none exceeds the upper bound.
        for k, m in enumerate(tail):
            for r in reversed(runs):
                if len(r) < sizes_hi:
                    r.append(m)
                    break
            else:
                runs.append(tail[k:])
                break
    return runs


def build_topology(
    seed: int = 42,
    n_meters: int = 200,
    n_substations: int = 2,
    feeders_per_substation: int = 6,
) -> Topology:
    rng = np.random.default_rng(seed)
    n_feeders = n_substations * feeders_per_substation
    feeders = [f"feeder_{i + 1:02d}" for i in range(n_feeders)]
    substations = {
        f"S{s + 1}": feeders[s * feeders_per_substation:(s + 1) * feeders_per_substation]
        for s in range(n_substations)
    }
    sub_of = {f: s for s, fs in substations.items() for f in fs}

    meters: List[MeterV5] = []
    for i in range(n_meters):
        hh = HH_TYPES[i % len(HH_TYPES)]
        feeder = feeders[i % n_feeders]
        has_solar = i % 7 == 0
        meters.append(MeterV5(
            meter_id=f"MS212-TN-{i + 1:04d}",
            feeder_id=feeder,
            phase=PHASES[i % len(PHASES)],
            distance_m=float(rng.integers(60, 800)),
            hh_type=hh[0],
            baseline_kW=hh[1],
            kW_min=hh[2],
            kW_max=hh[3],
            has_solar=has_solar,
            pv_capacity_kW=float(rng.uniform(2.5, 5.0)) if has_solar else 0.0,
            base_pf=float(rng.uniform(0.93, 0.98)),
            comm_channel=COMM_CHANNELS[i % len(COMM_CHANNELS)],
            substation_id=sub_of[feeder],
            contract="PV" if has_solar else "no_PV",
        ))
    by_id = {m.meter_id: m for m in meters}

    # Service-cable segments: consecutive houses along each feeder.
    segments: Dict[str, List[str]] = {}
    for feeder in feeders:
        ordered = sorted((m for m in meters if m.feeder_id == feeder), key=lambda m: (m.distance_m, m.meter_id))
        for k, run in enumerate(_cut_runs([m.meter_id for m in ordered], 3, 6, rng), 1):
            seg = f"{feeder}_seg{k:02d}"
            segments[seg] = run
            for mid in run:
                by_id[mid].segment_id = seg

    # DCUs: via-DCU meters walked feeder by feeder, so a DCU can span two adjacent feeders.
    via = [
        m.meter_id
        for f in feeders
        for m in sorted((m for m in meters if m.feeder_id == f), key=lambda m: (m.distance_m, m.meter_id))
        if m.comm_channel != DIRECT_CHANNEL
    ]
    dcus: Dict[str, List[str]] = {}
    for k, run in enumerate(_cut_runs(via, 20, 30, rng), 1):
        d = f"DCU-{k:02d}"
        dcus[d] = run
        for mid in run:
            by_id[mid].dcu_id = d

    # Assets: batches tied to one model, assigned by a shuffled order so each spans feeders.
    batch_model = {f"B{b + 1}": MODELS[b % len(MODELS)] for b in range(N_BATCHES)}
    order = rng.permutation(n_meters)
    for rank, idx in enumerate(order):
        m = meters[int(idx)]
        b = f"B{rank % N_BATCHES + 1}"
        m.batch_id = b
        m.model = batch_model[b]
        m.firmware = FIRMWARE_BY_MODEL[m.model]
        # About a quarter of the meters are 9-14 years old.
        if rng.random() < 0.25:
            age_y = float(rng.uniform(9.0, 14.0))
        else:
            age_y = float(rng.uniform(0.3, 8.9))
        m.install_date = START_DATE - timedelta(days=int(age_y * 365.25))
        m.location = "outdoor" if rng.random() < 0.35 else "indoor"
        if rng.random() < 0.08:
            m.occupant_change = START_DATE - timedelta(days=int(rng.integers(5, 90)))
        m.prior_fraud_cases = int(rng.random() < 0.06)

    return Topology(meters=meters, substations=substations, segments=segments, dcus=dcus)


def assets_frame(topo: Topology) -> pd.DataFrame:
    return pd.DataFrame([{
        "meter_id": m.meter_id,
        "model": m.model,
        "batch_id": m.batch_id,
        "firmware": m.firmware,
        "install_date": m.install_date.isoformat(),
        "location": m.location,
    } for m in topo.meters])


def customers_frame(topo: Topology) -> pd.DataFrame:
    return pd.DataFrame([{
        "meter_id": m.meter_id,
        "contract": m.contract,
        "occupant_change_date": m.occupant_change.isoformat() if m.occupant_change else None,
        "prior_fraud_cases": m.prior_fraud_cases,
    } for m in topo.meters])


def registry_frame(topo: Topology) -> pd.DataFrame:
    """Static per-meter topology, as the partitioner and the map read it."""
    return pd.DataFrame([{
        "meter_id": m.meter_id,
        "feeder_id": m.feeder_id,
        "substation_id": m.substation_id,
        "segment_id": m.segment_id,
        "dcu_id": m.dcu_id,
        "phase": m.phase,
        "distance_from_transformer_m": m.distance_m,
        "household_type": m.hh_type,
        "comm_channel": m.comm_channel,
    } for m in topo.meters])
