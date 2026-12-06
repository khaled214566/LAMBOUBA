"""/api/root_cause and /api/health, with a stub backend (no model loading, no network)."""
import json
import threading
import urllib.error
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer

import pytest

from src.geo import serve
from src.geo.serve import OUT_OF_SCOPE, Handler, OutOfFamily

VERDICT = {"cause": "loose_terminal", "runner_up": "firmware_glitch", "confidence": 0.7, "suggested_family": None,
           "evidence": [{"tool": "asset", "fact": "old meter"}], "discarded": [], "explanation": "Local fault.",
           "source": "rule", "tool_trail": [], "validator": {}, "latency_s": 0.1,
           "cause_description": "A loose terminal."}


class StubRC:
    def available(self):
        return True

    def investigate(self, meter, time, lang):
        if meter == "NOPE":
            raise serve.UnknownMeter("Unknown meter NOPE")
        if meter == "SWAP":
            raise OutOfFamily(OUT_OF_SCOPE)
        return dict(VERDICT, lang=lang)


@pytest.fixture()
def base_url(monkeypatch):
    monkeypatch.setattr(Handler, "rc_backend", StubRC())
    monkeypatch.setattr(Handler, "backend", None)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory="."))
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


def test_root_cause_json_shape(base_url):
    status, body = _get(base_url + "/api/root_cause?meter=MS212-TN-0005&time=2026-11-26T10:00:00Z&lang=fr")
    assert status == 200
    d = json.loads(body)
    for k in ("cause", "runner_up", "confidence", "source", "evidence", "discarded", "explanation", "cause_description"):
        assert k in d
    assert d["lang"] == "fr"


def test_out_of_family_returns_422(base_url):
    status, body = _get(base_url + "/api/root_cause?meter=SWAP&time=2026-11-26T10:00:00Z")
    assert status == 422 and "six" not in body and "tamper_magnetic" in body and body == OUT_OF_SCOPE


def test_unknown_meter_404(base_url):
    assert _get(base_url + "/api/root_cause?meter=NOPE&time=2026-11-26T10:00:00Z")[0] == 404


def test_bad_request_400(base_url):
    assert _get(base_url + "/api/root_cause?meter=X")[0] == 400
    assert _get(base_url + "/api/root_cause?meter=X&time=2026-11-26T10:00:00Z&lang=de")[0] == 400


def test_health_reports_llm_flag(base_url, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_x")
    d = json.loads(_get(base_url + "/api/health")[1])
    assert d["root_cause"] is True and d["llm"] is True
    monkeypatch.delenv("GROQ_API_KEY")
    d = json.loads(_get(base_url + "/api/health")[1])
    assert d["llm"] is False
    assert "gsk_x" not in json.dumps(d)


def test_no_root_cause_backend_is_503(base_url, monkeypatch):
    monkeypatch.setattr(Handler, "rc_backend", None)
    assert _get(base_url + "/api/root_cause?meter=M&time=2026-11-26T10:00:00Z")[0] == 503
    assert json.loads(_get(base_url + "/api/health")[1])["root_cause"] is False


def test_out_of_scope_text_matches_spec():
    assert serve.OUT_OF_SCOPE == ("Root-cause investigation covers device_fault, meter drift/bias, "
                                  "over/undervoltage, power_cut, dropout/missing_data and tamper_magnetic.")


def test_plain_key_error_is_500_not_404(base_url, monkeypatch):
    class Boom(StubRC):
        def investigate(self, meter, time, lang):
            raise KeyError("function")

    monkeypatch.setattr(Handler, "rc_backend", Boom())
    assert _get(base_url + "/api/root_cause?meter=M&time=2026-11-26T10:00:00Z")[0] == 500


def test_default_dataset_follows_the_map(tmp_path):
    (tmp_path / "manifest.json").write_text('{"dataset": {"name": "v4"}}', encoding="utf-8")
    assert serve.default_dataset(tmp_path / "manifest.json") == "v4"
    assert serve.default_dataset(tmp_path / "missing.json") == "v5"
