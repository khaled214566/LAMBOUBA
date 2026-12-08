"""Grid incidents, flicker merging, jump catalogue and the scripted demo schedule."""
import pandas as pd

from src.monitor.archive import ReplayArchive
from src.monitor.build_replay import write_replay
from src.monitor.incidents import grid_incidents
from src.monitor.replay import merge_flicker, predicted_episodes

DAY = pd.Timestamp("2026-11-15", tz="UTC")
TRIP = range(20, 35)      # feeder_01 breaker open, minutes 20-34


def _rows():
    """Four meters on feeder_01 (all cut by a trip), one on feeder_02 with a lone tamper."""
    rows = []
    meters = [(f"M{i}", "feeder_01", "S1") for i in range(1, 5)] + [("M9", "feeder_02", "S1")]
    for m, feeder, sub in meters:
        for i in range(60):
            if feeder == "feeder_01" and i in TRIP:
                pred, t1 = "power_cut", "GENUINE_GRID_EVENT"
            elif m == "M9" and 40 <= i < 48:
                pred, t1 = "tamper_magnetic", "FALSIFICATION_ATTACK"
            else:
                pred, t1 = "normal", "NORMAL"
            rows.append({
                "meter_id": m, "feeder_id": feeder, "substation_id": sub,
                "event_timestamp": DAY + pd.Timedelta(minutes=i),
                "voltage_V": 0.0 if pred == "power_cut" else 231.0, "frequency_Hz": 50.0,
                "neutral_current_A": 4.0, "derived_load_kW": 1.5, "derived_export_kW": 0.0,
                "breaker_state": "OPEN" if pred == "power_cut" else "CLOSED",
                "pred_label_25": pred, "pred_label_tier1": t1, "label_25_confidence": 0.95,
                "unseen_in_training": False,
            })
    return pd.DataFrame(rows)


def _heads():
    rows = []
    for f in ("feeder_01", "feeder_02"):
        for i in range(60):
            open_ = f == "feeder_01" and i in TRIP
            rows.append({"feeder_id": f, "ts": DAY + pd.Timedelta(minutes=i), "head_voltage_V": 236.0,
                         "total_current_A": 0.0 if open_ else 80.0, "delivered_kW": 9.0,
                         "breaker_state": "OPEN" if open_ else "CLOSED", "tap_position": 0})
    return pd.DataFrame(rows)


def _subs():
    return pd.DataFrame([{"substation_id": "S1", "ts": DAY + pd.Timedelta(minutes=i), "mv_voltage_kV": 30.0,
                          "tap_position": 0, "total_kW": 40.0} for i in range(60)])


def _meters(rows):
    return rows[["meter_id", "feeder_id", "substation_id"]].drop_duplicates().set_index("meter_id").to_dict("index")


def test_feeder_trip_is_one_incident_named_from_the_feeder_head():
    rows = _rows()
    incidents = grid_incidents(predicted_episodes(rows), _meters(rows), _heads(), _subs())
    assert len(incidents) == 1
    inc = incidents[0]
    assert inc["pred_label_25"] == "feeder_breaker_open"
    assert inc["scope_id"] == "feeder_01" and inc["meter_ids"] == ["M1", "M2", "M3", "M4"]
    assert len(inc["member_ids"]) == 4 and inc["evidence"] == "feeder breaker OPEN"


def test_a_lone_meter_power_cut_is_not_an_incident():
    rows = _rows()
    rows = rows[rows["meter_id"].isin(["M1", "M9"])]
    assert grid_incidents(predicted_episodes(rows), _meters(rows), _heads(), _subs()) == []


def test_flicker_on_one_meter_merges_into_one_alert():
    def ep(label, a, b):
        return {"id": f"M1@{a}", "meter_id": "M1", "start": (DAY + pd.Timedelta(minutes=a)).isoformat(),
                "end": (DAY + pd.Timedelta(minutes=b)).isoformat(),
                "confirmed_at": (DAY + pd.Timedelta(minutes=a + 1)).isoformat(), "duration_min": b - a + 1,
                "pred_label_25": label, "pred_label_tier1": "DATA_QUALITY_ISSUE", "confidence": 0.8,
                "severity": "INFO"}
    eps = [ep("meter_drift", 0, 9), ep("constant_bias", 12, 14), ep("meter_drift", 18, 30), ep("meter_drift", 60, 70)]
    merged = merge_flicker(eps, gap_min=10)
    assert len(merged) == 2
    assert merged[0]["pred_label_25"] == "meter_drift" and merged[0]["duration_min"] == 31
    assert merge_flicker(eps, gap_min=0) == eps


def test_archive_serves_incidents_grouped_and_a_jump_catalogue(tmp_path):
    path = tmp_path / "demo.sqlite3"
    write_replay(path, _rows(), _heads(), _subs())
    archive = ReplayArchive(path)

    frame = archive.frame(25)
    grid = [a for a in frame["alerts"] if a["kind"] == "grid"]
    members = [a for a in frame["alerts"] if a["kind"] == "meter"]
    assert len(grid) == 1 and grid[0]["title"] == "feeder_breaker_open — feeder_01 · 4 meters affected"
    assert members and all(a["incident_id"] == grid[0]["id"] for a in members)

    entries = archive.catalog()["entries"]
    assert {(e["kind"], e["label"]) for e in entries} == {("grid", "feeder_breaker_open"), ("meter", "tamper_magnetic")}
    tamper = next(e for e in entries if e["label"] == "tamper_magnetic")
    assert tamper["start_seq"] == 40

    ep = archive.replay_episode("feeder_breaker_open", 40, alert_id=grid[0]["id"])
    assert ep["verdict"] == "power_cut" and ep["meter_id"] == "M1"


def test_demo_schedule_puts_six_anomalies_in_the_first_three_hours():
    from src.data_gen.v5.context import make_weather
    from src.data_gen.v5.demo import LIVE_MINUTES, N_DAYS, REPLAY_START, DemoScheduler
    from src.data_gen.v5.scheduler import START_TS
    from src.data_gen.v5.topology import build_topology

    topo = build_topology(seed=42, n_meters=200)
    sched = DemoScheduler(topo, make_weather(42, N_DAYS, START_TS), N_DAYS * 1440, seed=42)
    sched.schedule()
    live = [p for p in sched.plan if p["part"] == "live"]
    assert len(live) == 6
    assert all(REPLAY_START <= p["start_step"] and p["end_step"] <= REPLAY_START + LIVE_MINUTES for p in live)
    cat = sorted((p["start_step"], p["end_step"]) for p in sched.plan if p["part"] == "catalogue")
    assert all(b[0] >= a[1] + 30 for a, b in zip(cat, cat[1:]))
    # Nothing but the script is active between the start of the replay and the end of the run.
    for eps in sched.ep.values():
        for e in eps:
            assert e.end <= REPLAY_START or any(p["start_step"] <= e.start and e.end <= p["end_step"]
                                                for p in sched.plan)
