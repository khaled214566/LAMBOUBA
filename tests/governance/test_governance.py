"""Engineer sign-in, case decisions and the technician work order."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from functools import partial
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer

import pytest

from src.geo import serve
from src.geo.serve import Handler
from src.governance import store as store_mod
from src.governance.store import CaseConflict, CaseError, GovernanceStore
from src.governance.work_order import ai_fix_text, build_content, render_work_order_html

METER, TIME = "MS212-TN-0063", "2026-11-22T00:16:00Z"
EPISODE = "EP-MS212-TN-0063-12180"


@pytest.fixture(autouse=True)
def fast_hash(monkeypatch):
    monkeypatch.setattr(store_mod, "PBKDF2_ITERATIONS", 1000)


@pytest.fixture
def gov(tmp_path):
    g = GovernanceStore(tmp_path / "gov.db")
    g.create_user("eng", "correct-horse")
    return g


def _open(g, user, label="tamper_magnetic"):
    return g.mark_report_opened(episode_id=EPISODE, meter_id=METER, incident_timestamp=TIME, ai_label=label,
                                ai_confidence=0.98, ai_urgency="within_72h", alert_id="ALR-1", user=user)


# ── store ────────────────────────────────────────────────────────────────────
def test_passwords_are_hashed_and_checked(gov, tmp_path):
    assert gov.authenticate("eng", "correct-horse").username == "eng"
    assert gov.authenticate("eng", "wrong") is None
    assert gov.authenticate("nobody", "correct-horse") is None
    import sqlite3

    row = sqlite3.connect(tmp_path / "gov.db").execute("SELECT password_hash FROM users").fetchone()
    assert "correct-horse" not in row[0]


def test_sessions_resolve_and_end(gov):
    user = gov.authenticate("eng", "correct-horse")
    token = gov.create_session(user)
    assert gov.session_user(token) == user
    gov.end_session(token)
    assert gov.session_user(token) is None


def test_decision_needs_the_report_opened_first(gov):
    user = gov.authenticate("eng", "correct-horse")
    with pytest.raises(CaseConflict):
        gov.decide(EPISODE, user, "CONFIRM", ai_fix_text="1. x")
    case = _open(gov, user)
    assert case["status"] == "REPORT_OPENED" and case["report_opened_by_name"] == "eng"


def test_confirm_then_fix_issues_one_work_order_and_is_final(gov):
    user = gov.authenticate("eng", "correct-horse")
    _open(gov, user)
    tpl = ai_fix_text("tamper_magnetic")
    case = gov.decide(EPISODE, user, "CONFIRM", ai_fix_text=tpl)
    assert case["status"] == "CONFIRMED"
    with pytest.raises(CaseConflict):
        gov.decide(EPISODE, user, "DISMISS", ai_fix_text=None, comment="changed my mind")
    content = build_content(meter_id=METER, episode_id=EPISODE, incident_timestamp=TIME, ai_label="tamper_magnetic",
                            ai_urgency="within_72h", decision=case["decision"])
    case = gov.submit_fix(EPISODE, user, "  " + tpl.replace("\n", "\n\n") + " ", content)
    assert case["status"] == "WORK_ORDER_ISSUED"
    assert case["decision"]["fix_mode"] == "kept"
    assert case["work_order"]["number"].startswith("WO-") and case["work_order"]["version"] == 1
    with pytest.raises(CaseConflict):
        gov.submit_fix(EPISODE, user, "another fix", content)


def test_rectify_requires_a_different_label_and_a_comment(gov):
    user = gov.authenticate("eng", "correct-horse")
    _open(gov, user)
    with pytest.raises(CaseError):
        gov.decide(EPISODE, user, "RECTIFY", ai_fix_text="", corrected_label="tamper_magnetic", comment="x")
    with pytest.raises(CaseError):
        gov.decide(EPISODE, user, "RECTIFY", ai_fix_text="", corrected_label="meter_drift")
    with pytest.raises(CaseError):
        gov.decide(EPISODE, user, "RECTIFY", ai_fix_text="", corrected_label="other", comment="x")
    case = gov.decide(EPISODE, user, "RECTIFY", ai_fix_text="", corrected_label="other",
                      corrected_other="Loose neutral at the cabinet", comment="Seen on site photos")
    assert case["status"] == "RECTIFIED"
    assert case["decision"]["ai_label"] == "tamper_magnetic"  # the AI's original diagnosis is kept
    case = gov.submit_fix(EPISODE, user, "Tighten the neutral.", {"meter_id": METER})
    assert case["decision"]["fix_mode"] == "edited"


def test_dismiss_closes_the_case_without_a_fix(gov):
    user = gov.authenticate("eng", "correct-horse")
    _open(gov, user)
    with pytest.raises(CaseError):
        gov.decide(EPISODE, user, "DISMISS", ai_fix_text=None)
    case = gov.decide(EPISODE, user, "DISMISS", ai_fix_text=None, comment="flag cleared", reason_code="sensor_glitch")
    assert case["status"] == "DISMISSED"
    with pytest.raises(CaseConflict):
        gov.submit_fix(EPISODE, user, "anything", {})


def test_work_order_prints_the_engineer_text_verbatim_and_hides_ai_details():
    decision = {"decision": "CONFIRM"}
    content = build_content(meter_id=METER, episode_id=EPISODE, incident_timestamp=TIME, ai_label="tamper_magnetic",
                            ai_urgency="within_72h", decision=decision)
    content.update(action="Remove the magnet <now> & reseal.", approved_by="eng",
                   issued_at="2026-12-11T10:12:00+00:00", version=1, number="WO-2026-12-11-00001")
    page = render_work_order_html(content, "en")
    assert "Remove the magnet &lt;now&gt; &amp; reseal." in page
    assert "Within 72 hours" in page and "Magnet tampering" in page and "WO-2026-12-11-00001" in page
    assert "confidence" not in page.lower()
    assert "Fraude par aimant" in render_work_order_html(content, "fr")


# ── server ───────────────────────────────────────────────────────────────────
class StubReports:
    dataset = "v5"
    calls = 0
    confidence = 0.98

    def available(self):
        return True

    def report_dict(self, meter, time, lang):
        if meter != METER:
            raise KeyError(f"Unknown meter {meter!r}")
        StubReports.calls += 1
        return {"episode_id": EPISODE, "meter_id": meter, "timestamp": "2026-11-22T00:16:00+00:00",
                "section_1_verdict": {"final_label_25": "tamper_magnetic", "confidence": self.confidence},
                "technician": {"severity": {"urgency": "within_72h"}}}

    def report(self, meter, time, lang, fmt, root_cause=None):
        self.report_dict(meter, time, lang)
        return "text/html; charset=utf-8", "<html><body>engineer report</body></html>"


@pytest.fixture
def server(gov, monkeypatch):
    monkeypatch.setattr(Handler, "governance", gov)
    monkeypatch.setattr(Handler, "backend", StubReports())
    monkeypatch.setattr(Handler, "rc_backend", None)
    monkeypatch.setattr(Handler, "monitor", None)
    monkeypatch.setattr(Handler, "replay", None)
    monkeypatch.setattr(Handler, "_case_ctx", {})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory="."))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


def client():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()), NoRedirect())


def call(opener, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data else {})
    try:
        with opener.open(req, timeout=10) as r:
            return r.status, r.read().decode("utf-8"), dict(r.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8"), dict(exc.headers)


def test_everything_but_login_needs_a_session(server):
    c = client()
    assert call(c, f"{server}/api/me")[0] == 401
    assert call(c, f"{server}/api/report?meter={METER}&time={TIME}")[0] == 401
    status, _, headers = call(c, f"{server}/frontend/")
    assert status == 302 and headers["Location"].startswith("/login?next=")
    assert call(c, f"{server}/login")[0] == 200
    assert call(c, f"{server}/api/health")[0] == 401
    for path in ("/", "/frontend", "/frontend/index.html", "/frontend/js/app.js", "/frontend/login.html",
                 "/web/", "/data/geo/manifest.json"):
        status, _, headers = call(c, f"{server}{path}")
        assert status == 302 and headers["Location"].startswith("/login?next="), path
    assert call(c, f"{server}/api/login", {"username": "eng", "password": "nope"})[0] == 401


def test_login_cookie_is_httponly_and_next_stays_on_site(server):
    c = client()
    status, body, headers = call(c, f"{server}/api/login",
                                 {"username": "eng", "password": "correct-horse", "next": "//evil.example/"})
    assert status == 200 and json.loads(body)["next"] == "/frontend/"
    assert "HttpOnly" in headers["Set-Cookie"] and "SameSite=Lax" in headers["Set-Cookie"]
    assert json.loads(call(c, f"{server}/api/me")[1]) == {"username": "eng", "full_name": None, "role": "engineer"}
    call(c, f"{server}/api/logout", {})
    assert call(c, f"{server}/api/me")[0] == 401


def test_full_case_flow_over_http(server):
    c = client()
    call(c, f"{server}/api/login", {"username": "eng", "password": "correct-horse"})
    q = f"meter={METER}&time={TIME}&lang=en"
    view = json.loads(call(c, f"{server}/api/case?{q}")[1])
    assert view["status"] == "NEW" and view["report_opened_at"] is None and len(view["labels"]) == 26
    args = {"meter": METER, "time": TIME, "lang": "en"}
    assert call(c, f"{server}/api/case/decision", {**args, "decision": "CONFIRM"})[0] == 409

    assert call(c, f"{server}/api/report?{q}&alert_id=ALR-1")[1] == "<html><body>engineer report</body></html>"
    view = json.loads(call(c, f"{server}/api/case?{q}")[1])
    assert view["status"] == "REPORT_OPENED" and view["report_opened_by"] == "eng"

    status, body, _ = call(c, f"{server}/api/case/decision",
                           {**args, "decision": "RECTIFY", "corrected_label": "tamper_terminal_cover", "comment": "c"})
    view = json.loads(body)
    assert status == 200 and view["status"] == "RECTIFIED"
    assert view["fix_template"] == ai_fix_text("tamper_terminal_cover", "en")

    status, body, _ = call(c, f"{server}/api/case/fix", {**args, "final_fix_text": "Check the terminal cover seal."})
    view = json.loads(body)
    assert view["status"] == "WORK_ORDER_ISSUED" and view["fix"]["mode"] == "edited"
    cases = json.loads(call(c, f"{server}/api/cases")[1])["cases"]
    assert cases == [{"episode_id": EPISODE, "alert_id": "ALR-1", "meter_id": METER,
                      "incident_timestamp": "2026-11-22T00:16:00+00:00", "status": "WORK_ORDER_ISSUED"}]

    status, page, _ = call(c, f"{server}/api/work_order?episode={EPISODE}&lang=fr")
    assert status == 200 and "Check the terminal cover seal." in page and "Ordre d&#x27;intervention" in page
    assert call(c, f"{server}/api/work_order?episode=EP-unknown&lang=en")[0] == 404
    assert call(client(), f"{server}/api/work_order?episode={EPISODE}&lang=en")[0] == 401



def test_work_order_prints_a_kept_fix_in_its_own_language():
    from src.governance.work_order import action_text, ai_fix_text
    content = {"label": "tamper_magnetic", "action": ai_fix_text("tamper_magnetic", "en")}
    assert action_text(content, "fr") == ai_fix_text("tamper_magnetic", "fr") != content["action"]
    assert action_text(content, "en") == content["action"]
    edited = dict(content, action="Check the seal and call me.")
    assert action_text(edited, "fr") == "Check the seal and call me."
def test_console_files_are_revalidated_on_every_load(server, tmp_path, monkeypatch):
    c = client()
    call(c, f"{server}/api/login", {"username": "eng", "password": "correct-horse"})
    status, _, headers = call(c, f"{server}/frontend/js/app.js")
    assert status == 200 and headers.get("Cache-Control") == "no-cache"


def test_kept_fix_in_another_console_language_is_recorded_as_kept(gov):
    from src.governance.work_order import WO_LANGS
    user = gov.authenticate("eng", "correct-horse")
    _open(gov, user)
    gov.decide(EPISODE, user, "CONFIRM", ai_fix_text=ai_fix_text("tamper_magnetic", "en"))
    case = gov.submit_fix(EPISODE, user, ai_fix_text("tamper_magnetic", "fr"), {"meter_id": METER},
                          ai_fix_variants=[ai_fix_text("tamper_magnetic", l) for l in WO_LANGS])
    assert case["decision"]["fix_mode"] == "kept"


def test_safe_next_refuses_other_hosts():
    from src.geo.serve import _safe_next
    for bad in ("//evil.example", "/\t/evil.example", "/\n/evil.example", "/\\evil.example",
                "https://evil.example", "evil.example", "/\x7f/evil.example"):
        assert _safe_next(bad) == "/frontend/", repr(bad)
    assert _safe_next("/frontend/?x=1#a") == "/frontend/?x=1#a"
    assert _safe_next("/web/") == "/web/"


def test_older_database_loses_the_display_name_column(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE users (user_id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE "
                     "COLLATE NOCASE, display_name TEXT NOT NULL, password_hash TEXT NOT NULL, salt TEXT NOT NULL, "
                     "created_at TEXT NOT NULL)")
    g = GovernanceStore(path)
    g.create_user("eng", "correct-horse")
    with sqlite3.connect(path) as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(users)")}
    assert "display_name" not in cols and g.authenticate("eng", "correct-horse").username == "eng"


def test_reset_cases_forgets_decisions_and_restarts_work_order_numbers(gov):
    user = gov.authenticate("eng", "correct-horse")
    case = _open(gov, user)
    case = gov.decide(EPISODE, user, "CONFIRM", ai_fix_text=ai_fix_text("tamper_magnetic"))
    gov.submit_fix(EPISODE, user, "Reseal.", {"meter_id": METER})
    assert gov.reset_cases() == 1
    assert gov.case(EPISODE) is None and gov.statuses() == []
    assert gov.authenticate("eng", "correct-horse") is not None
    _open(gov, user)
    gov.decide(EPISODE, user, "CONFIRM", ai_fix_text=ai_fix_text("tamper_magnetic"))
    case = gov.submit_fix(EPISODE, user, "Reseal.", {"meter_id": METER})
    assert case["work_order"]["number"].endswith("-00001")


def test_system_account_cannot_sign_in_and_does_not_count_as_an_engineer(gov):
    system = gov.system_user()
    assert gov.system_user() == system and gov.user_count() == 1
    assert gov.authenticate(system.username, "") is None


def test_auto_issue_confirms_and_issues_a_work_order_once(gov):
    content = build_content(meter_id=METER, episode_id=EPISODE, incident_timestamp=TIME, ai_label="tamper_magnetic",
                            ai_urgency="within_72h", decision={"decision": "CONFIRM"})
    args = dict(episode_id=EPISODE, meter_id=METER, incident_timestamp=TIME, ai_label="tamper_magnetic",
                ai_confidence=1.0, ai_urgency="within_72h", alert_id="ALR-1",
                fix_text=ai_fix_text("tamper_magnetic"), content=content)
    case = gov.auto_issue(**args)
    assert case["status"] == "WORK_ORDER_ISSUED" and case["decision"]["decision"] == "CONFIRM"
    assert case["decision"]["fix_mode"] == "kept" and case["decision"]["engineer_name"] == "ai-auto"
    assert gov.work_order(EPISODE)["automatic"] is True
    number = case["work_order"]["number"]
    assert gov.auto_issue(**args)["work_order"]["number"] == number
    user = gov.authenticate("eng", "correct-horse")
    assert _open(gov, user)["status"] == "WORK_ORDER_ISSUED"  # opening the report later keeps the status
    with pytest.raises(CaseConflict):
        gov.decide(EPISODE, user, "DISMISS", ai_fix_text=None, comment="no")


def test_full_confidence_case_is_issued_automatically_over_http(server, monkeypatch):
    monkeypatch.setattr(StubReports, "confidence", 1.0)
    c = client()
    call(c, f"{server}/api/login", {"username": "eng", "password": "correct-horse"})
    q = f"meter={METER}&time=2026-11-22T00:16:00Z&lang=fr&alert_id=ALR-9"
    status, body, _ = call(c, f"{server}/api/case?{q}")
    view = json.loads(body)
    assert status == 200 and view["auto"] is True and view["status"] == "WORK_ORDER_ISSUED"
    assert view["fix"]["mode"] == "kept" and view["work_order"]["number"].startswith("WO-")
    status, _, _ = call(c, f"{server}/api/case/decision",
                        {"meter": METER, "time": "2026-11-22T00:16:00Z", "decision": "DISMISS", "comment": "x"})
    assert status == 409
    status, page, _ = call(c, f"{server}/api/work_order?episode={EPISODE}&lang=fr")
    assert status == 200 and "Émis automatiquement" in page and "ai-auto" not in page
    assert json.loads(call(c, f"{server}/api/cases")[1])["cases"][0]["alert_id"] == "ALR-9"


# ── decision log ─────────────────────────────────────────────────────────────
def test_decision_log_names_the_operator_and_survives_a_demo_reset(gov, tmp_path):
    gov.create_user("jdoe", "correct-horse", "Jane Doe")
    jane = gov.authenticate("jdoe", "correct-horse")
    eng = gov.authenticate("eng", "correct-horse")
    assert jane.operator_name == "Jane Doe" and eng.operator_name == "eng"
    _open(gov, eng)
    case = gov.decide(EPISODE, jane, "RECTIFY", ai_fix_text="1. x", corrected_label="tamper_terminal_cover",
                      comment="cover seal broken")
    content = build_content(meter_id=METER, episode_id=EPISODE, incident_timestamp=TIME, ai_label="tamper_magnetic",
                            ai_urgency="within_72h", decision=case["decision"])
    gov.submit_fix(EPISODE, eng, "Replace the seal.", content)

    fix, dec = gov.decision_log()
    assert (dec["action"], dec["operator_name"], dec["username"]) == ("DECISION", "Jane Doe", "jdoe")
    assert (dec["decision"], dec["corrected_label"], dec["comment"]) == ("RECTIFY", "tamper_terminal_cover",
                                                                        "cover seal broken")
    assert (dec["ai_label"], dec["ai_confidence"], dec["meter_id"]) == ("tamper_magnetic", 0.98, METER)
    assert dec["occurred_at"].endswith("+00:00")
    assert (fix["action"], fix["operator_name"], fix["fix_mode"], fix["fix_text"]) == (
        "FIX_SUBMITTED", "eng", "edited", "Replace the seal.")
    assert fix["work_order_number"].startswith("WO-")
    assert [r["action"] for r in gov.decision_log(operator="Jane Doe")] == ["DECISION"]
    assert [r["action"] for r in gov.decision_log(action="FIX_SUBMITTED")] == ["FIX_SUBMITTED"]
    assert gov.decision_log_operators() == ["eng", "Jane Doe"]

    gov.reset_cases()
    assert len(gov.decision_log()) == 2


def test_decision_log_refuses_updates_and_deletes(gov, tmp_path):
    import sqlite3

    user = gov.authenticate("eng", "correct-horse")
    _open(gov, user)
    gov.decide(EPISODE, user, "DISMISS", ai_fix_text=None, comment="meter swap")
    conn = sqlite3.connect(tmp_path / "gov.db")
    for sql in ("UPDATE decision_events SET operator_name = 'someone else'", "DELETE FROM decision_events"):
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(sql)
    assert conn.execute("SELECT operator_name FROM decision_events").fetchall() == [("eng",)]


def test_failed_decisions_and_auto_issue_are_not_logged(gov):
    user = gov.authenticate("eng", "correct-horse")
    _open(gov, user)
    with pytest.raises(CaseError):
        gov.decide(EPISODE, user, "DISMISS", ai_fix_text=None)  # no comment
    gov.auto_issue(episode_id="EP-auto", meter_id=METER, incident_timestamp=TIME, ai_label="tamper_magnetic",
                   ai_confidence=1.0, ai_urgency=None, alert_id=None, fix_text="1. x", content={})
    assert gov.decision_log() == []


def test_older_database_gets_full_names_and_the_demo_account_is_named(tmp_path):
    import sqlite3

    from src.governance.seed import DEMO_FULL_NAME, DEMO_USERNAME, ensure_demo_user

    db = tmp_path / "old.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE users (user_id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE "
                 "COLLATE NOCASE, is_system INTEGER NOT NULL DEFAULT 0, password_hash TEXT NOT NULL, "
                 "salt TEXT NOT NULL, created_at TEXT NOT NULL)")
    conn.execute("INSERT INTO users (username, password_hash, salt, created_at) VALUES (?, 'x', '00', 'now')",
                 (DEMO_USERNAME,))
    conn.commit()
    conn.close()
    g = GovernanceStore(db)
    assert ensure_demo_user(g) is False
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT full_name FROM users").fetchone() == (DEMO_FULL_NAME,)
    g.set_full_name(DEMO_USERNAME, "Someone Else", only_if_empty=True)
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT full_name FROM users").fetchone() == (DEMO_FULL_NAME,)


def test_decision_log_over_http(server, gov):
    c = client()
    call(c, f"{server}/api/login", {"username": "eng", "password": "correct-horse"})
    q = f"meter={METER}&time={TIME}&lang=fr"
    call(c, f"{server}/api/report?{q}")
    args = {"meter": METER, "time": TIME, "lang": "fr"}
    call(c, f"{server}/api/case/decision", {**args, "decision": "DISMISS", "reason_code": "data_gap", "comment": "c"})
    data = json.loads(call(c, f"{server}/api/decision_log?lang=fr")[1])
    assert data["operators"] == ["eng"]
    (event,) = data["events"]
    assert event["decision"] == "DISMISS" and event["reason_code"] == "data_gap" and event["ai_name"]
    status, body, headers = call(c, f"{server}/api/decision_log/csv?action=DECISION")
    assert status == 200 and "attachment" in headers["Content-Disposition"]
    assert body.lstrip("\ufeff").splitlines()[0].startswith("event_id,occurred_at,operator_name")
    assert call(c, f"{server}/api/decision_log?action=BOGUS")[0] == 400
    assert call(client(), f"{server}/api/decision_log")[0] == 401


# ── accounts and the administrator ───────────────────────────────────────────
def test_demo_admin_is_created_once_and_only_without_an_administrator(gov):
    from src.governance.seed import DEMO_ADMIN_PASSWORD, DEMO_ADMIN_USERNAME, ensure_demo_admin

    assert gov.admin_count() == 0
    assert ensure_demo_admin(gov) is True
    admin = gov.authenticate(DEMO_ADMIN_USERNAME, DEMO_ADMIN_PASSWORD)
    assert admin.is_admin and admin.full_name == "Demo Administrator"
    assert ensure_demo_admin(gov) is False
    assert gov.authenticate("eng", "correct-horse").is_admin is False


def test_create_user_checks_username_password_and_role(gov):
    for bad in ("ab", "has space", "-lead", "x" * 41):
        with pytest.raises(ValueError, match="username"):
            gov.create_user(bad, "long-enough-pw", "Name")
    with pytest.raises(ValueError, match="password"):
        gov.create_user("short_pw", "1234567", "Name")
    with pytest.raises(ValueError, match="role"):
        gov.create_user("rolebad", "long-enough-pw", "Name", role="root")
    with pytest.raises(ValueError, match="already taken"):
        gov.create_user("ENG", "long-enough-pw", "Name")


def test_older_database_gets_roles(tmp_path):
    import sqlite3

    db = tmp_path / "old.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE users (user_id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE "
                     "COLLATE NOCASE, is_system INTEGER NOT NULL DEFAULT 0, password_hash TEXT NOT NULL, "
                     "salt TEXT NOT NULL, created_at TEXT NOT NULL)")
    g = GovernanceStore(db)
    g.create_user("lead", "long-enough-pw", "Lead", role="admin")
    assert [(u["username"], u["role"]) for u in g.list_users()] == [("lead", "admin")]


def test_only_an_admin_can_list_and_create_accounts_over_http(server, gov):
    gov.create_user("boss", "admin-password", "Ada Boss", role="admin")
    eng = client()
    call(eng, f"{server}/api/login", {"username": "eng", "password": "correct-horse"})
    assert call(eng, f"{server}/api/users")[0] == 403
    new = {"username": "jdoe", "full_name": "Jane Doe", "password": "jane-password", "role": "engineer"}
    assert call(eng, f"{server}/api/users", new)[0] == 403
    assert call(client(), f"{server}/api/users")[0] == 401

    adm = client()
    call(adm, f"{server}/api/login", {"username": "boss", "password": "admin-password"})
    assert json.loads(call(adm, f"{server}/api/me")[1])["role"] == "admin"
    status, body, _ = call(adm, f"{server}/api/users", new)
    assert status == 201 and json.loads(body) == {"username": "jdoe", "full_name": "Jane Doe", "role": "engineer"}
    assert call(adm, f"{server}/api/users", new)[0] == 409
    assert call(adm, f"{server}/api/users", {**new, "username": "x2", "full_name": " "})[0] == 400
    assert call(adm, f"{server}/api/users", {**new, "username": "x3", "password": "short"})[0] == 400
    users = {u["username"]: u for u in json.loads(call(adm, f"{server}/api/users")[1])["users"]}
    assert users["jdoe"]["created_by"] == "Ada Boss" and users["eng"]["created_by"] is None
    assert "ai-auto" not in users

    jane = client()
    assert call(jane, f"{server}/api/login", {"username": "jdoe", "password": "jane-password"})[0] == 200
    assert json.loads(call(jane, f"{server}/api/me")[1]) == {"username": "jdoe", "full_name": "Jane Doe",
                                                             "role": "engineer"}
