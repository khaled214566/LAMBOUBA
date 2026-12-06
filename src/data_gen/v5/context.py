"""
EnergyMind v5 — weather and background records
==============================================
Hourly Sfax weather for the simulated fortnight, and the maintenance and DCU
events that no root cause produced: old meters that never fail, firmware pushes
that change nothing, packet-loss bursts with no outage. These decoys share
their wording with the records real causes leave, so no single record names a
cause.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from src.data_gen.v5 import knobs
from src.data_gen.v5.topology import Topology

#: The closed set of maintenance actions. Records describe events, never diagnoses.
ACTIONS: Tuple[str, ...] = (
    "meter replaced",
    "firmware update pushed to batch {batch}",
    "tap changed to position {pos}",
    "planned outage {start}–{end}",
    "inspection visit",
    "customer disconnected (non-payment)",
    "customer reconnected",
    "terminal tightened",
)


def iso(ts: pd.Timestamp) -> str:
    """The timestamp format every v5 file uses (same as v4's ``isoformat``)."""
    return ts.tz_convert("UTC").floor("s").isoformat()


def make_weather(seed: int, n_days: int, start: pd.Timestamp) -> pd.DataFrame:
    rng = np.random.default_rng(seed + 101)
    hours = pd.date_range(start, periods=n_days * 24, freq="h", tz="UTC")
    hod = hours.hour.to_numpy()
    day = np.arange(len(hours)) // 24

    daily_mean = 19.0 + rng.normal(0.0, 1.5, n_days)
    hot_days = rng.choice(np.arange(1, max(2, n_days - 1)), size=min(knobs.HOT_SPELL_DAYS, max(1, n_days - 2)),
                          replace=False)
    shape = np.cos(2 * np.pi * (hod - 14) / 24)  # peak at 14:00
    temp = daily_mean[day] + 5.0 * shape
    for d in hot_days:
        sel = day == d
        temp[sel] = 24.5 + rng.uniform(0.0, 1.5) + 8.5 * shape[sel]
    temp = temp + rng.normal(0.0, 0.4, len(hours))

    rain = np.zeros(len(hours))
    spell_hours: List[int] = []
    for _ in range(knobs.RAIN_SPELLS):
        length = int(rng.integers(6, 13))
        s = int(rng.integers(0, max(1, len(hours) - length)))
        idx = np.arange(s, s + length)
        rain[idx] += rng.gamma(2.0, 2.2, length)
        spell_hours.extend(idx.tolist())
    rain = np.round(rain, 1)
    temp[rain > 0] -= 3.0

    storm = np.zeros(len(hours), dtype=bool)
    n_storm = int(rng.integers(knobs.STORM_HOURS[0], knobs.STORM_HOURS[1] + 1))
    n_in_rain = (n_storm + 1) // 2
    in_rain = rng.choice(sorted(set(spell_hours)), size=min(n_in_rain, len(set(spell_hours))), replace=False)
    storm[in_rain] = True
    while storm.sum() < n_storm:
        storm[int(rng.integers(0, len(hours)))] = True

    return pd.DataFrame({
        "hour_ts": [iso(h) for h in hours],
        "temp_C": np.round(temp, 1),
        "rain_mm": rain,
        "storm": storm,
    })


def hot_hours(weather: pd.DataFrame, threshold_C: float = knobs.HEAT_C) -> pd.Series:
    return weather["temp_C"] >= threshold_C


def storm_hours(weather: pd.DataFrame) -> pd.Series:
    return weather["storm"].astype(bool)


def heavy_rain_hours(weather: pd.DataFrame, mm: float = knobs.HEAVY_RAIN_MM) -> pd.Series:
    return weather["rain_mm"] >= mm


def _random_ts(rng: np.random.Generator, start: pd.Timestamp, n_days: int) -> pd.Timestamp:
    return start + pd.Timedelta(minutes=int(rng.integers(0, n_days * 1440)))


def background_records(
    topo: Topology, weather: pd.DataFrame, seed: int, n_days: int
) -> Tuple[List[Dict], List[Dict]]:
    """Maintenance and DCU events that no cause produced (the decoys)."""
    rng = np.random.default_rng(seed + 202)
    start = pd.Timestamp(weather["hour_ts"].iloc[0])
    meter_ids = [m.meter_id for m in topo.meters]
    batches = sorted({m.batch_id for m in topo.meters})
    maint: List[Dict] = []

    def add(kind: str, asset: str, action: str, ts: pd.Timestamp) -> None:
        maint.append({"ts": iso(ts), "asset_kind": kind, "asset_id": asset, "action": action})

    for _ in range(knobs.DECOY_FIRMWARE_PUSHES):
        b = batches[int(rng.integers(0, len(batches)))]
        add("batch", b, f"firmware update pushed to batch {b}", _random_ts(rng, start, n_days))
    for _ in range(knobs.DECOY_METER_REPLACEMENTS):
        add("meter", meter_ids[int(rng.integers(0, len(meter_ids)))], "meter replaced", _random_ts(rng, start, n_days))
    subs = sorted(topo.substations)
    for _ in range(knobs.DECOY_TAP_CHANGES):
        add("substation", subs[int(rng.integers(0, len(subs)))], "tap changed to position 0",
            _random_ts(rng, start, n_days))
    for _ in range(knobs.DECOY_INSPECTIONS):
        add("meter", meter_ids[int(rng.integers(0, len(meter_ids)))], "inspection visit", _random_ts(rng, start, n_days))
    for _ in range(knobs.DECOY_TERMINAL_TIGHTENED):
        add("meter", meter_ids[int(rng.integers(0, len(meter_ids)))], "terminal tightened",
            _random_ts(rng, start, n_days))

    dcu_ids = sorted(topo.dcus)
    dcu: List[Dict] = []
    for _ in range(knobs.DECOY_PACKET_LOSS_BURSTS):
        d = dcu_ids[int(rng.integers(0, len(dcu_ids)))]
        dcu.append({"ts": iso(_random_ts(rng, start, n_days)), "dcu_id": d, "event": "packet_loss_burst",
                    "value": float(round(rng.uniform(5.0, 40.0), 1))})
    for _ in range(knobs.DECOY_LINK_FLAPS):
        d = dcu_ids[int(rng.integers(0, len(dcu_ids)))]
        t0 = _random_ts(rng, start, n_days)
        dcu.append({"ts": iso(t0), "dcu_id": d, "event": "link_down", "value": 0.0})
        dcu.append({"ts": iso(t0 + pd.Timedelta(minutes=int(rng.integers(1, 4)))), "dcu_id": d,
                    "event": "link_up", "value": 0.0})

    maint.sort(key=lambda r: (r["ts"], r["asset_id"], r["action"]))
    dcu.sort(key=lambda r: (r["ts"], r["dcu_id"], r["event"]))
    return maint, dcu
