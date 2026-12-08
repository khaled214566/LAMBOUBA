"""/api/root_cause and /api/health, with a stub backend (no model loading, no network)."""
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from src.geo import serve
from src.geo.serve import OUT_OF_SCOPE, Handler, OutOfFamily

VERDICT = {"cause": "loose_terminal", "runner_up": "firmware_glitch", "confidence": 0.7, "suggested_family": None,
           "evidence": [{"tool": "asset", "fact": "old meter"}], "discarded": [], "explanation": "Local fault.",
           "source": "rule", "tool_trail": [], "validator": {}, "latency_s": 0.1,
           "cause_description": "A loose terminal."}


class StubRC:
    client = None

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


def test_report_includes_the_completed_investigation(base_url, monkeypatch):
    from src.rootcause import investigator

    reports = serve.ReportBackend("v5")
    monkeypatch.setattr(reports, "available", lambda: True)

    def report_dict(meter, time, lang):
        return {"meter_id": meter, "timestamp": time, "episode_id": "case-1", "executive_note": "Test episode",
                "technician": {"lang": lang},
                "section_1_verdict": {"final_label_25": "device_fault", "architecture_name": "test",
                                      "decision_mode": "confirm", "triggers": [], "baseline_b_ewma": {}},
                "section_2_why_classified": {"whitebox_trace": []},
                "section_3_why_thresholds": [], "section_5_counterfactual_margin": {}}

    monkeypatch.setattr(reports, "report_dict", report_dict)
    calls = []

    def investigate(ctx, *args, **kwargs):
        calls.append(ctx.lang)
        if ctx.lang == "en":
            verdict = dict(VERDICT, source="rule_fallback", discarded=[{"source": "surge_damage", "why": "no surge"}])
        else:
            verdict = dict(VERDICT, source="llm", provider="Groq", explanation="New findings")
        return SimpleNamespace(to_dict=lambda: verdict)

    monkeypatch.setattr(investigator, "investigate", investigate)
    monkeypatch.setattr(Handler, "backend", reports)
    store = SimpleNamespace(has_meter=lambda meter: True)
    monkeypatch.setattr(Handler, "rc_backend", serve.RootCauseBackend(reports, store=store, client=None, cache=None))

    def url(path, lang, time="2026-11-26T11:00:00+01:00", **params):
        q = urllib.parse.urlencode(dict(meter="MS212-TN-0005", time=time, lang=lang, **params))
        return f"{base_url}/api/{path}?{q}"

    latest = url("report", "fr", root_cause="1")
    english_investigation = url("report", "fr", investigation_lang="en")
    assert "Cause racine probable" not in _get(latest)[1]
    assert _get(english_investigation)[0] == 404

    status, body = _get(url("root_cause", "en", time="2026-11-26T10:00:00Z"))
    assert status == 200 and json.loads(body)["source"] == "rule_fallback"
    status, body = _get(latest)
    assert status == 200 and "Cause racine probable" in body and "old meter" in body
    assert "surge_damage" in body

    assert _get(url("root_cause", "fr"))[0] == 200
    assert "New findings" in _get(latest)[1]
    status, body = _get(english_investigation)
    assert status == 200 and "Local fault." in body and "New findings" not in body
    assert calls == ["en", "fr"]  # Opening a report never runs the investigator.


def test_health_reports_llm_flag(base_url, monkeypatch):
    monkeypatch.delenv("AGENTROUTER_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "openai_x")
    monkeypatch.setenv("GROQ_API_KEY", "groq_x")
    monkeypatch.delenv("ROOTCAUSE_GROQ_FALLBACK", raising=False)
    reports = SimpleNamespace(dataset="v5", available=lambda: True)
    monkeypatch.setattr(Handler, "rc_backend", serve.RootCauseBackend(reports, store=object()))
    d = json.loads(_get(base_url + "/api/health")[1])
    assert d["root_cause"] is True and d["llm"] is True
    assert "openai_x" not in json.dumps(d)

    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setattr(Handler, "rc_backend", serve.RootCauseBackend(reports, store=object()))
    d = json.loads(_get(base_url + "/api/health")[1])
    assert d["llm"] is False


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


def test_report_translates_the_investigation_into_its_language(monkeypatch):
    from src.rootcause.llm_client import ScriptedClient

    reply = {"content": json.dumps({"explanation": "Défaut local.", "facts": ["compteur ancien"], "reasons": []})}
    client = ScriptedClient([reply])
    rc = serve.RootCauseBackend(SimpleNamespace(dataset="v5"), store=object(), client=client, cache=None)
    key = ("M1", serve._utc_anchor("2026-11-26T10:00:00Z").isoformat())
    rc._verdicts[key] = {"en": dict(VERDICT, source="llm", provider="AgentRouter", model="gpt-6.2-sol", lang="en")}

    fr = rc.report_result("M1", "2026-11-26T10:00:00Z", report_lang="fr")
    assert fr["explanation"] == "Défaut local." and fr["evidence"][0] == {"tool": "asset", "fact": "compteur ancien"}
    assert fr["cause"] == "loose_terminal" and fr["translated_from"] == "en" and fr["lang"] == "fr"
    assert rc.report_result("M1", "2026-11-26T10:00:00Z", report_lang="fr") == fr  # cached: one request only
    assert rc.report_result("M1", "2026-11-26T10:00:00Z", report_lang="en")["explanation"] == "Local fault."
    assert len(client.calls) == 1 and client.calls[0]["json_mode"]


def test_translation_keeps_the_original_when_the_answer_does_not_fit():
    from src.rootcause.investigator import translate_verdict
    from src.rootcause.llm_client import ScriptedClient

    v = dict(VERDICT, lang="en")
    bad = ScriptedClient([{"content": json.dumps({"explanation": "x", "facts": [], "reasons": []})}])
    assert translate_verdict(v, "fr", bad)["explanation"] == "Local fault."
    assert translate_verdict(v, "fr", None)["explanation"] == "Local fault."
