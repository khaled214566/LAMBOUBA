"""The v5 monitoring replay behind the PowerSense console (no model, synthetic frames)."""
import numpy as np
import pandas as pd
import pytest

from src.monitor.archive import ReplayArchive
from src.monitor.build_replay import write_replay
from src.monitor.replay import DayReplay, ReplayClock, predicted_episodes, severity_of

DAY = pd.Timestamp("2026-11-26", tz="UTC")


def _frame():
    """Two meters on two feeders, 60 minutes. M1 has a 6-minute overvoltage burst at 00:10."""
    rows = []
    for m, feeder, sub in (("M1", "feeder_01", "S1"), ("M2", "feeder_07", "S2")):
        for i in range(60):
            pred = "overvoltage" if (m == "M1" and 10 <= i < 16) else "normal"
            rows.append({
                "meter_id": m, "feeder_id": feeder, "substation_id": sub,
                "event_timestamp": DAY + pd.Timedelta(minutes=i),
                "voltage_V": 262.0 if pred == "overvoltage" else 230.0 + (i % 3),
                "frequency_Hz": 50.0, "neutral_current_A": 4.0, "derived_load_kW": 1.5,
                "derived_export_kW": 0.2, "breaker_state": "CLOSED",
                "pred_label_25": pred,
                "pred_label_tier1": "GENUINE_GRID_EVENT" if pred != "normal" else "NORMAL",
                "label_25_confidence": 0.9,
            })
    return pd.DataFrame(rows)


def _heads():
    rows = []
    for f, s in (("feeder_01", "S1"), ("feeder_07", "S2")):
        for i in range(60):
            rows.append({"feeder_id": f, "ts": DAY + pd.Timedelta(minutes=i), "head_voltage_V": 236.0,
                         "total_current_A": 40.0 + i, "delivered_kW": 9.0, "breaker_state": "CLOSED",
                         "tap_position": 5})
    return pd.DataFrame(rows)


def _subs():
    return pd.DataFrame([{"substation_id": s, "ts": DAY + pd.Timedelta(minutes=i), "mv_voltage_kV": 30.1,
                          "tap_position": 5, "total_kW": 100.0} for s in ("S1", "S2") for i in range(60)])


@pytest.fixture()
def replay():
    return DayReplay(_frame(), _heads(), _subs(), daily_load=pd.DataFrame(
        {"day": ["2026-11-25", "2026-11-26"], "feeder_id": ["feeder_01", "feeder_01"], "load_kW": [10.0, 12.0]}),
        model_f1=0.9784, date="2026-11-26")


def test_severity_mapping():
    assert severity_of("FALSIFICATION_ATTACK") == "HIGH"
    assert severity_of("EQUIPMENT_FAULT") == severity_of("GENUINE_GRID_EVENT") == "MEDIUM"
    assert severity_of("DATA_QUALITY_ISSUE") == "INFO"


def test_predicted_episodes_come_from_predictions_and_need_confirmation():
    eps = predicted_episodes(_frame())
    assert len(eps) == 1
    e = eps[0]
    assert e["meter_id"] == "M1" and e["pred_label_25"] == "overvoltage" and e["severity"] == "MEDIUM"
    assert e["start"] == (DAY + pd.Timedelta(minutes=10)).isoformat()
    assert e["confirmed_at"] == (DAY + pd.Timedelta(minutes=11)).isoformat()  # 2 of 5
    f = _frame()
    f.loc[(f.meter_id == "M2") & (f.event_timestamp == DAY + pd.Timedelta(minutes=30)), "pred_label_25"] = "dropout"
    f.loc[(f.meter_id == "M2") & (f.event_timestamp == DAY + pd.Timedelta(minutes=30)), "pred_label_tier1"] = "DATA_QUALITY_ISSUE"
    assert len(predicted_episodes(f)) == 1  # a single-minute blip is never confirmed


def test_normal_operating_states_are_not_alerts():
    f = _frame()
    m2 = (f.meter_id == "M2") & (f.event_timestamp >= DAY + pd.Timedelta(minutes=40))         & (f.event_timestamp < DAY + pd.Timedelta(minutes=50))
    f.loc[m2, "pred_label_25"] = "normal_export_q2"   # tier-1 NORMAL: solar export, not an anomaly
    f.loc[m2, "pred_label_tier1"] = "NORMAL"
    assert all(e["meter_id"] == "M1" for e in predicted_episodes(f))


def test_clock_advances_and_wraps():
    t = [100.0]
    c = ReplayClock(start_minute=1438, speed=60.0, now=lambda: t[0])
    assert c.minute() == 1438
    t[0] += 3.0
    assert c.minute() == 1  # wraps past midnight


def test_alerts_only_after_confirmation(replay):
    assert replay.alerts(at=DAY + pd.Timedelta(minutes=10))["alerts"] == []
    a = replay.alerts(at=DAY + pd.Timedelta(minutes=20))
    assert a["unread_count"] == 1 and a["alerts"][0]["severity"] == "MEDIUM"
    assert a["alerts"][0]["rc_eligible"] is True and a["alerts"][0]["report_time"]
    replay.mark_read(at=DAY + pd.Timedelta(minutes=20))
    assert replay.alerts(at=DAY + pd.Timedelta(minutes=20))["unread_count"] == 0
    assert replay.alerts(severity="HIGH", at=DAY + pd.Timedelta(minutes=20))["alerts"] == []


def test_test_archive_replays_individual_minutes_without_future_alert_details(tmp_path):
    rows = _frame()
    rows["unseen_in_training"] = rows["meter_id"] == "M2"
    rows.loc[rows["event_timestamp"] == DAY + pd.Timedelta(minutes=12), "label_25_confidence"] = 0.2
    path = tmp_path / "replay.sqlite3"
    write_replay(path, rows, _heads(), _subs())
    archive = ReplayArchive(path)

    first = archive.frame(0)
    assert first["timestamp"] == DAY.isoformat() and first["metadata"]["interval_ms"] == 1000
    assert set(first["meters"]) == {"M1", "M2"} and first["alerts"] == []
    assert first["metadata"]["meters"]["M2"]["unseen_in_training"] is True
    assert archive.frame(1)["timestamp"] == (DAY + pd.Timedelta(minutes=1)).isoformat()
    assert archive.frame(10)["alerts"] == []  # first prediction has not confirmed
    assert archive.reports(10)["reports"] == []

    confirmed = archive.frame(11)
    assert archive.frame(11) == confirmed  # a repeated request has no side effects
    alert, = confirmed["alerts"]
    assert alert["active"] and alert["end"] == confirmed["timestamp"]
    assert alert["confidence"] == 0.9 and alert["duration_min"] == 2
    assert archive.replay_episode("overvoltage", 11)["labels"][-1] == "00:11"
    assert archive.frame(16)["alerts"][0]["active"] is False
    assert archive.frame(17)["alerts"] == []
    assert archive.reports(16)["reports"][0]["status"] == "RESOLVED"
    assert archive.frame(59)["finished"] is True
    with pytest.raises(KeyError):
        archive.frame(60)


def test_dashboard_numbers_and_substations(replay):
    d = replay.dashboard(at=DAY + pd.Timedelta(minutes=12))
    assert d["total_load_kw"] == 3.0 and d["active_meters"] == 2 and d["active_alerts"] == 1
    assert d["model_f1_pct"] == 97.84 and d["live_timestamp"].startswith("2026-11-26 00:12")
    assert [s["substation_id"] for s in d["substations"]] == ["S1", "S2"]
    assert d["substations"][0]["feeders"][0]["head_voltage_V"] == 236.0
    assert len(d["trend_labels"]) == len(d["trend_values"]) == 13
    one = replay.dashboard(at=DAY + pd.Timedelta(minutes=12), feeder_id="feeder_07")
    assert one["total_load_kw"] == 1.5 and one["active_alerts"] == 0
    week = replay.dashboard(days=7, at=DAY + pd.Timedelta(minutes=12), feeder_id="feeder_01")
    assert week["trend_labels"] == ["2026-11-25", "2026-11-26"] and week["trend_values"] == [10.0, 12.0]


def test_live_meter_view_and_switch(replay):
    v = replay.live(at=DAY + pd.Timedelta(minutes=12), feeder_id="feeder_01")
    assert v["meter_id"] == "M1" and v["voltage_V"] == 262.0 and v["prediction"]["label"] == "overvoltage"
    assert v["feeder_head"]["head_voltage_V"] == 236.0 and len(v["chart_voltages"]) == 13
    s = replay.live(at=DAY + pd.Timedelta(minutes=12), meter_id="M1", switch_meter=True)
    assert s["meter_id"] == "M2"


def test_reports_rows_and_csv(replay):
    r = replay.reports(at=DAY + pd.Timedelta(minutes=13))
    assert r["reports"][0]["status"] == "ACTIVE" and r["reports"][0]["parameter"] == "overvoltage"
    assert replay.reports(at=DAY + pd.Timedelta(minutes=40))["reports"][0]["status"] == "RESOLVED"
    csv = replay.reports_csv(at=DAY + pd.Timedelta(minutes=40))
    assert csv.splitlines()[0].startswith("event_id,") and "M1" in csv


def test_replay_episode_cycles_real_episodes(replay):
    classes = replay.replay_classes()
    assert classes == [{"label": "overvoltage", "count": 1}]
    ep = replay.replay_episode("overvoltage")
    assert ep["meter_id"] == "M1" and ep["signal"] == "voltage_V" and ep["verdict"] == "overvoltage"
    assert len(ep["labels"]) == len(ep["anomaly_series"]) == len(ep["normal_series"])
    assert max(ep["anomaly_series"]) == 262.0
    with pytest.raises(KeyError):
        replay.replay_episode("tamper_magnetic")


def test_xai_view_from_a_real_report_shape():
    from src.monitor.replay import xai_view

    alert = {"id": "M1@x", "meter_id": "M1", "label": "overvoltage", "tier1": "GENUINE_GRID_EVENT",
             "confidence": 0.93, "report_time": "2026-11-26T00:11:00+00:00", "rc_eligible": True,
             "feeder_id": "feeder_01", "substation_id": "S1"}
    report = {"technician": {"verdict": {"name": "Overvoltage"}, "summary": "Voltage above 253 V.",
                             "checklist": {"steps": [{"text": "Check the tap changer", "expect": "tap 5"}]}},
              "section_2_why_classified": {"top_shap_features": [
                  {"feature": "voltage_V", "value": 262.0, "shap_contribution": 3.0},
                  {"feature": "residual_voltage_V", "value": 20.0, "shap_contribution": -1.0}]}}
    x = xai_view(alert, report, lang="fr")
    assert x["title"].startswith("Overvoltage") and x["subtitle"] == "Voltage above 253 V."
    assert x["top_features"][0] == {"feature": "voltage_V", "name": "Tension d'alimentation", "impact_pct": 75.0,
                                    "direction": "supports", "reading": x["top_features"][0]["reading"], "note": ""}
    assert x["top_features"][0]["reading"].startswith("262")
    assert x["top_features"][1]["direction"] == "against"
    assert x["actions"] == ["Check the tap changer — tap 5"] and x["alert_id"] == "M1@x" and x["rc_eligible"]


def test_xai_view_notes_a_flag_that_fired_earlier_in_the_episode():
    from src.monitor.replay import xai_view

    alert = {"id": "M1@x", "meter_id": "M1", "label": "tamper_magnetic", "confidence": 0.9,
             "start": "2026-11-15T06:06:00+00:00", "report_time": "2026-11-15T06:08:00+00:00"}
    report = {"section_2_why_classified": {"top_shap_features": [
        {"feature": "magnetic_field_detected", "value": 0.0, "shap_contribution": -1.7}]}}
    history = pd.DataFrame({
        "event_timestamp": [f"2026-11-15T06:{m:02d}:00+00:00" for m in (5, 6, 7, 8, 9)],
        "magnetic_field_detected": [1, 1, 1, 0, 1]})
    f = xai_view(alert, report, history=history)["top_features"][0]
    assert f["reading"] == "No"
    assert f["note"] == "Fired earlier in this episode: 2 of 3 minutes, last at 06:07."
