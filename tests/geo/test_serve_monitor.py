"""PowerSense console endpoints on the server, with a stub monitor (no model, no network)."""
import json
import threading
import urllib.error
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from src.geo.serve import Handler


class StubMonitor:
    def __init__(self):
        self.read = False
        self.replays = []

    def feeders_info(self):
        return {"feeders": ["feeder_01"], "substations": {"S1": ["feeder_01"]}, "date": "2026-11-26"}

    def dashboard(self, days=0, feeder_id="ALL"):
        return {"total_load_kw": 3.0, "days": days, "feeder_id": feeder_id}

    def live(self, feeder_id="ALL", meter_id=None, switch_meter=False):
        if feeder_id == "nope":
            raise KeyError("Unknown feeder 'nope'")
        return {"meter_id": meter_id or "M1", "switch": switch_meter}

    def alerts(self, severity="ALL"):
        return {"alerts": [{"id": "M1@t", "title": "<img src=x>"}], "unread_count": 0 if self.read else 1,
                "severity": severity}

    def alert(self, alert_id):
        if alert_id != "M1@t":
            raise KeyError(alert_id)
        return {"id": "M1@t", "meter_id": "M1", "label": "overvoltage", "tier1": "GENUINE_GRID_EVENT",
                "confidence": 0.9, "report_time": "2026-11-26T00:11:00+00:00", "rc_eligible": True}

    def latest_alert(self):
        return self.alert("M1@t")

    def mark_read(self):
        self.read = True
        return 1

    def reports(self):
        return {"reports": [{"event_id": "M1@t"}]}

    def reports_csv(self):
        return "event_id\nM1@t\n"

    def replay_classes(self):
        return [{"label": "overvoltage", "count": 1}]

    def replay_episode(self, label):
        if label != "overvoltage":
            raise KeyError(label)
        self.replays.append(label)
        return {"verdict": label}


class StubReports:
    dataset = "v5"

    def available(self):
        return True

    def report_dict(self, meter, time, lang):
        return {"technician": {"summary": f"summary-{lang}", "verdict": {"name": "Overvoltage"},
                               "checklist": {"steps": [{"text": "Check tap", "expect": ""}]}},
                "section_2_why_classified": {"top_shap_features": [
                    {"feature": "voltage_V", "value": 262.0, "shap_contribution": 2.0}]}}


@pytest.fixture()
def base(monkeypatch, tmp_path):
    mon = StubMonitor()
    monkeypatch.setattr(Handler, "monitor", mon)
    monkeypatch.setattr(Handler, "backend", StubReports())
    monkeypatch.setattr(Handler, "rc_backend", None)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(tmp_path)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", mon
    srv.shutdown()


def _req(url, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), e.read().decode("utf-8")


def test_get_endpoints_pass_their_parameters(base):
    url, _ = base
    assert json.loads(_req(url + "/api/feeders")[2])["feeders"] == ["feeder_01"]
    d = json.loads(_req(url + "/api/dashboard?days=7&feeder_id=feeder_01")[2])
    assert d["days"] == 7 and d["feeder_id"] == "feeder_01"
    v = json.loads(_req(url + "/api/monitoring/live?feeder_id=ALL&meter_id=M9&switch_meter=true")[2])
    assert v == {"meter_id": "M9", "switch": True}
    assert json.loads(_req(url + "/api/alerts?severity=HIGH")[2])["severity"] == "HIGH"
    assert json.loads(_req(url + "/api/reports")[2])["reports"][0]["event_id"] == "M1@t"
    assert json.loads(_req(url + "/api/replay-classes")[2])["classes"][0]["label"] == "overvoltage"


def test_csv_download(base):
    url, _ = base
    status, ctype, body = _req(url + "/api/reports/csv")
    assert status == 200 and ctype.startswith("text/csv") and body.startswith("event_id")


def test_mark_read_and_replay_are_posts(base):
    url, mon = base
    assert _req(url + "/api/alerts/mark-read", "POST", {})[0] == 200 and mon.read
    s, _, b = _req(url + "/api/replay-episode", "POST", {"label": "overvoltage"})
    assert s == 200 and json.loads(b)["verdict"] == "overvoltage"
    assert _req(url + "/api/replay-episode", "POST", {"label": "zzz"})[0] == 404
    assert _req(url + "/api/replay-episode", "POST", None)[0] == 400


def test_xai_uses_the_episode_report_in_the_chosen_language(base):
    url, _ = base
    x = json.loads(_req(url + "/api/xai?alert_id=M1%40t&lang=fr")[2])
    assert x["subtitle"] == "summary-fr" and x["top_features"][0]["impact_pct"] == 100.0
    assert json.loads(_req(url + "/api/xai?lang=de")[2])["subtitle"] == "summary-en"  # only EN and FR are served
    assert _req(url + "/api/xai?alert_id=nope")[0] == 404


def test_unknown_feeder_is_404_and_no_monitor_is_503(base, monkeypatch):
    url, _ = base
    assert _req(url + "/api/monitoring/live?feeder_id=nope")[0] == 404
    monkeypatch.setattr(Handler, "monitor", None)
    assert _req(url + "/api/dashboard")[0] == 503


def test_indexed_replay_does_not_use_the_full_day_monitor(base, monkeypatch):
    url, _ = base
    monkeypatch.setattr(Handler, "monitor", None)
    monkeypatch.setattr(Handler, "replay", SimpleNamespace(
        frame=lambda seq: {"seq": seq},
        reports=lambda seq: {"reports": [{"seq": seq}]},
    ))
    assert json.loads(_req(url + "/api/replay/frame")[2]) == {"seq": 0}
    assert json.loads(_req(url + "/api/replay/frame?seq=1")[2]) == {"seq": 1}
    assert json.loads(_req(url + "/api/reports?seq=1")[2]) == {"reports": [{"seq": 1}]}
    assert _req(url + "/api/reports?seq=")[0] == 400


def test_missing_static_file_is_a_clean_404(base):
    url, _ = base
    status, _, _ = _req(url + "/no-such-file.ico")
    assert status == 404


def test_static_server_keeps_dotenv_private(base, tmp_path):
    url, _ = base
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend" / "index.html").write_text("Console", encoding="utf-8")
    (tmp_path / "src").mkdir()
    for path in (".env", "src/.env"):
        (tmp_path / path).write_text("OPENAI_API_KEY=test-key\n", encoding="utf-8")
        assert _req(f"{url}/{path}")[0] == 404
        assert _req(f"{url}/{path}", method="HEAD")[0] == 404
    assert _req(url + "/frontend/")[2] == "Console"
