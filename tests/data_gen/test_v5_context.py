import pandas as pd

from src.data_gen.v5 import knobs
from src.data_gen.v5.context import (
    ACTIONS,
    background_records,
    heavy_rain_hours,
    hot_hours,
    make_weather,
)
from src.data_gen.v5.topology import build_topology

START = pd.Timestamp("2026-11-13", tz="UTC")


def test_weather_hourly_and_has_storms_heat_rain():
    w = make_weather(seed=42, n_days=14, start=START)
    assert list(w.columns) == ["hour_ts", "temp_C", "rain_mm", "storm"]
    assert len(w) == 14 * 24
    assert 4 <= int(w["storm"].sum()) <= 8
    assert hot_hours(w).sum() >= 6 and heavy_rain_hours(w).sum() >= 6
    assert 7 <= w["temp_C"].min() and w["temp_C"].max() <= 35


def test_background_actions_are_events_not_diagnoses():
    topo = build_topology(42)
    w = make_weather(42, 14, START)
    maint, dcu = background_records(topo, w, seed=42, n_days=14)
    banned = ("surge", "defect", "fraud", "faulty", "cause", "damaged", "ingress", "regression")
    assert all(not any(b in r["action"].lower() for b in banned) for r in maint)
    assert all(any(r["action"].startswith(a.split("{")[0]) for a in ACTIONS) for r in maint)
    assert sum("firmware update pushed" in r["action"] for r in maint) == knobs.DECOY_FIRMWARE_PUSHES
    assert sum(r["action"] == "meter replaced" for r in maint) == knobs.DECOY_METER_REPLACEMENTS
    assert sum(r["event"] == "packet_loss_burst" for r in dcu) == knobs.DECOY_PACKET_LOSS_BURSTS
    assert all(r["dcu_id"] in topo.dcus for r in dcu)


def test_deterministic():
    topo = build_topology(42)
    a = make_weather(42, 14, START)
    b = make_weather(42, 14, START)
    assert a.equals(b)
    assert background_records(topo, a, 42, 14) == background_records(topo, b, 42, 14)
