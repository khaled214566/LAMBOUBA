import json

import numpy as np
import pandas as pd
import pytest

from src.data_gen.v5.generate import generate_v5

FILES = ("telemetry", "feeder_head", "substation", "assets", "customers", "maintenance_log", "dcu_log", "weather")


@pytest.fixture(scope="module")
def small_run(tmp_path_factory):
    a = tmp_path_factory.mktemp("v5a")
    b = tmp_path_factory.mktemp("v5b")
    generate_v5(a, seed=7, n_meters=48, n_days=2)
    generate_v5(b, seed=7, n_meters=48, n_days=2)
    return a, b


@pytest.fixture(scope="module")
def tel(small_run):
    return pd.read_parquet(small_run[0] / "telemetry.parquet")


@pytest.fixture(scope="module")
def key(small_run):
    return pd.read_parquet(small_run[0] / "answer_key" / "root_causes.parquet")


def test_all_files_written(small_run):
    out = small_run[0]
    for name in FILES:
        assert (out / f"{name}.parquet").exists(), name
    assert (out / "answer_key" / "root_causes.parquet").exists()
    meta = json.loads((out / "v5_meta.json").read_text(encoding="utf-8"))
    assert meta["n_meters"] == 48 and "cause_event_counts" in meta and "label_episodes_vs_v4" in meta


def test_byte_identical(small_run):
    a, b = small_run
    for p in sorted(a.rglob("*.parquet")):
        assert p.read_bytes() == (b / p.relative_to(a)).read_bytes(), p.name


def test_telemetry_shape_and_topology_columns(tel):
    assert len(tel) == 48 * 2 * 1440
    cols = list(tel.columns)
    assert cols[cols.index("feeder_id") + 1:cols.index("feeder_id") + 4] == ["substation_id", "segment_id", "dcu_id"]
    assert tel.loc[tel["comm_channel"] == "Cellular-4G", "dcu_id"].isna().all()


def test_no_label_or_cause_columns_outside_answer_key(small_run):
    for p in small_run[0].glob("*.parquet"):
        cols = set(pd.read_parquet(p).columns)
        assert not cols & {"cause", "is_trap", "_event", "trap_kind"}, p.name
        assert p.name == "telemetry.parquet" or "label" not in cols, p.name


def test_cover_flags_latched(tel):
    for lab, col in (("tamper_top_cover", "top_cover_opened"), ("tamper_terminal_cover", "terminal_cover_opened")):
        rows = tel[tel["label"] == lab]
        assert len(rows) and (rows[col] == 1).all(), lab


def test_power_cut_rows_breaker_open_or_nan(tel):
    pc = tel[tel["label"] == "power_cut"]
    assert len(pc)
    ok = (pc["breaker_state"] == "OPEN") | pc["voltage_V"].isna()
    assert ok.all()


def test_comms_lost_rows_nan_but_labelled_power_cut(tel, key):
    xf = key[key["cross_family"]]
    assert len(xf), "small run should hold at least one cross-family event"
    for _, ev in xf.iterrows():
        rows = tel[(tel["meter_id"] == ev["representative"]) & (tel["event_timestamp"] >= ev["start_ts"])
                   & (tel["event_timestamp"] < ev["end_ts"])]
        assert (rows["label"] == "power_cut").all() and rows["voltage_V"].isna().all()


def test_head_breaker_open_matches_feeder_trip(small_run, key, tel):
    head = pd.read_parquet(small_run[0] / "feeder_head.parquet")
    trips = key[key["cause"] == "feeder_breaker_trip"]
    for _, ev in trips.iterrows():
        feeder = tel.loc[tel["meter_id"] == ev["representative"], "feeder_id"].iloc[0]
        h = head[(head["feeder_id"] == feeder) & (head["ts"] >= ev["start_ts"]) & (head["ts"] < ev["end_ts"])]
        assert (h["breaker_state"] == "OPEN").all() and (h["delivered_kW"] == 0).all()


def test_voltage_labels_follow_v_range(tel):
    ov = tel[tel["label"] == "overvoltage"]["voltage_V"]
    uv = tel[tel["label"] == "undervoltage"]["voltage_V"]
    assert len(ov) and ov.between(254, 268).all()
    assert len(uv) and uv.between(175, 204).all()


def test_substation_and_weather_grain(small_run):
    sub = pd.read_parquet(small_run[0] / "substation.parquet")
    assert list(sub.columns) == ["substation_id", "ts", "mv_voltage_kV", "tap_position", "total_kW"]
    assert len(sub) == 2 * 2 * 1440
    w = pd.read_parquet(small_run[0] / "weather.parquet")
    assert len(w) == 48
