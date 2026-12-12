"""
EnergyMind Tunisia — Console Server with On-Demand Field Reports
================================================================
Serves the PowerSense console at ``/frontend/`` and the map at ``/web/``.
The console reads one prepared test minute per frame request:

    GET /api/replay/frame?seq=0
    GET /api/health
    GET /api/report?meter=MS212-TN-0005&time=2026-11-26T00:01:00Z&lang=fr[&format=html|md|json][&root_cause=1][&print=1]
        (root_cause=1 adds the finished investigation, in the report's language;
         print=1 opens the browser's print dialog, for Save as PDF)
    GET /api/root_cause?meter=...&time=...&lang=fr      (v5 only; on click)

Engineer validation (every page and API except /login needs a signed-in engineer):

    GET  /login                       POST /api/login {username, password}    POST /api/logout
    GET  /api/me                      GET  /api/cases (status of every case, for the alert badges)
    GET  /api/case?meter=&time=&lang=  POST /api/case/decision    POST /api/case/fix
    GET  /api/work_order?episode=EP-...&lang=en|fr   (printable technician work order)
    GET  /api/decision_log?operator=&action=DECISION|FIX_SUBMITTED&lang=   (who decided what, newest first)
    GET  /api/decision_log/csv?operator=&action=     (the same rows as CSV, UTC times)
    GET  /api/users                   POST /api/users {username, full_name, password, role}   (admins only)

Reports are generated on click, from the deployed white-box escalator and the
same held-out telemetry the map shows. The language model is called only when
the operator clicks "Investigate root cause" (and once more to translate the
finished investigation when the other-language report is opened). The default
model is gpt-6.2-sol via AgentRouter, else the OpenAI API (see llm_client). Without a working provider, the rule
baseline answers. The detector loads on the first report request.

Usage::

    python -m src.monitor.build_replay     # prepare the v5 test replay once
    python -m src.geo.serve                # v5, port 8777
    python -m src.geo.serve --dataset v3 --port 8000
    python -m src.data_gen.v5.demo && python -m src.monitor.build_demo
    python -m src.geo.serve --dataset demo # the 3-minute demo replay
"""

from __future__ import annotations

import argparse
import csv
import http.cookies
import io
import json
import logging
import math
import re
import threading
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, BinaryIO, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlencode, urlparse, urlsplit

import pandas as pd

from src.data.config import MODELS_DIR, PROJECT_ROOT
from src.governance.store import (DISMISS_REASONS, OTHER_LABEL, SESSION_HOURS, CaseConflict, CaseError,
                                  GovernanceStore, User)
from src.monitor.archive import ReplayArchive, ReplayUnavailable

logger = logging.getLogger(__name__)

LANGS = ("en", "fr")
#: Opens collapsed sections (they would print closed), then the print dialog.
PRINT_SCRIPT = ("<script>window.addEventListener('load',function(){"
                "document.querySelectorAll('details').forEach(function(d){d.open=true;});"
                "window.print();});</script>")
FORMATS = ("html", "md", "json")
STATIC_DIRS = (Path("frontend"), Path("web"), Path("data/geo"))
OUT_OF_SCOPE = ("Root-cause investigation covers device_fault, meter drift/bias, over/undervoltage, power_cut, "
                "dropout/missing_data and tamper_magnetic.")


class OutOfFamily(ValueError):
    """The detector's class has no root-cause candidates (HTTP 422)."""


class UnknownMeter(LookupError):
    """The meter is not in the v5 store (HTTP 404)."""


class ReportBackend:
    """Lazily loads the deployed escalation service and the map's telemetry."""

    def __init__(self, dataset: str = "v4", history_hours: int = 24):
        from src.geo.build import DATASETS

        if dataset not in DATASETS:
            raise ValueError(f"unknown dataset {dataset!r}")
        self.dataset = dataset
        self.spec = DATASETS[dataset]
        self.history = pd.Timedelta(hours=history_hours)
        self._lock = threading.Lock()
        self._svc = None
        self._by_meter: Dict[str, pd.DataFrame] = {}
        self._cache: Dict[Tuple[str, ...], Tuple[str, str]] = {}

    @property
    def model_dir(self) -> Path:
        return MODELS_DIR / self.spec["detector"]

    def available(self) -> bool:
        return (self.model_dir / "deployed_escalator.joblib").exists()

    def _ensure_loaded(self) -> None:
        if self._svc is not None:
            return
        from src.data.loader import NeighborhoodDataLoader
        from src.models.escalation_service import EscalationService

        logger.info("Loading deployed escalation service from %s ...", self.model_dir)
        self._svc = EscalationService.load_deployed(self.model_dir)
        loader = NeighborhoodDataLoader(processed_dir=self.spec["processed_dir"])
        day = pd.Timestamp(self.spec["operational_date"], tz="UTC")
        lo, hi = day - self.history, day + pd.Timedelta(days=self.spec.get("operational_days", 1))
        frames = []
        for split in self.spec.get("splits", ("test_temporal", "test_spatial")):
            df = loader.load_processed_split(split)
            ts = pd.to_datetime(df["event_timestamp"], utc=True)
            frames.append(df.loc[(ts >= lo) & (ts < hi)])
        allrows = pd.concat(frames, ignore_index=True)
        self._by_meter = {m: g for m, g in allrows.groupby("meter_id", sort=False)}
        logger.info("Report backend ready: %d meters, %d rows", len(self._by_meter), len(allrows))

    def report_dict(self, meter: str, time: str, lang: str) -> Dict[str, Any]:
        """The JSON technician report for the episode at ``time`` (no root-cause section)."""
        with self._lock:
            self._ensure_loaded()
            if meter not in self._by_meter:
                raise KeyError(f"Unknown meter {meter!r} for dataset {self.dataset}.")
            detail = self._svc.detail_at(self._by_meter[meter], time)
            return self._svc.generate_report(detail["summary"].episode_id, output_format="json", lang=lang)

    def history_of(self, meter: str) -> Optional[pd.DataFrame]:
        """The meter's loaded telemetry rows (None before a report has been built)."""
        return self._by_meter.get(meter)

    def report(self, meter: str, time: str, lang: str, fmt: str,
               root_cause: Optional[Dict[str, Any]] = None) -> Tuple[str, str]:
        """Returns (content_type, body)."""
        from src.models.technician_report import render_report_html, render_report_markdown

        key = (meter, time, lang, fmt, json.dumps(root_cause, sort_keys=True, default=str) if root_cause else "")
        with self._lock:
            if key in self._cache:
                return self._cache[key]
        rep = self.report_dict(meter, time, lang)
        if root_cause:
            rep.setdefault("technician", {})["root_cause"] = _no_nan(dict(root_cause))
        with self._lock:
            if fmt == "json":
                out = ("application/json; charset=utf-8", json.dumps(rep, indent=2, default=str))
            elif fmt == "md":
                out = ("text/markdown; charset=utf-8", render_report_markdown(rep))
            else:
                out = ("text/html; charset=utf-8", render_report_html(rep))
            self._cache[key] = out
            return out


def _no_nan(x: Any) -> Any:
    if isinstance(x, float) and x != x or x in (float("inf"), float("-inf")):
        return None
    if isinstance(x, dict):
        return {k: _no_nan(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_no_nan(v) for v in x]
    return x


def _utc_anchor(value: str) -> pd.Timestamp:
    ts = pd.to_datetime(value, utc=True)
    if pd.isna(ts):
        raise ValueError("time must be an ISO timestamp")
    return ts


def default_dataset(manifest_path: Path = PROJECT_ROOT / "data" / "geo" / "manifest.json") -> str:
    """The dataset the built map shows, so reports match the episodes on screen (v5 if unknown)."""
    try:
        return json.loads(Path(manifest_path).read_text(encoding="utf-8"))["dataset"]["name"]
    except (OSError, ValueError, KeyError, TypeError):
        return "v5"


def _compact_report(rep: Dict[str, Any]) -> Dict[str, Any]:
    """What the investigator's ``report`` tool returns: the verdict and the readings, not the audit trail."""
    tech = rep.get("technician") or {}
    return {
        "label": rep.get("section_1_verdict", {}).get("final_label_25"),
        "confidence": rep.get("section_1_verdict", {}).get("confidence"),
        "summary": tech.get("summary"),
        "narrative": tech.get("narrative"),
        "key_readings": tech.get("key_readings"),
        "severity": {k: v for k, v in (tech.get("severity") or {}).items() if k != "raised_because"},
    }


class RootCauseBackend:
    """On-click root-cause investigation for the v5 dataset."""

    def __init__(self, report_backend: ReportBackend, store: Any = None, client: Any = "auto", cache: Any = "auto"):
        from src.rootcause.llm_client import InvestigationCache, configured_clients

        self.reports = report_backend
        self._store = store
        self.fallback_clients = ()
        if client == "auto":
            clients = configured_clients()
            client = clients[0] if clients else None
            self.fallback_clients = clients[1:]
        self.client = client
        root = getattr(report_backend, "spec", {}).get("store_root")
        if cache == "auto":
            cache = InvestigationCache(root / "llm_cache") if root else InvestigationCache()
        self.cache = cache
        self._lock = threading.Lock()
        self._verdicts: Dict[Tuple[str, str], Dict[str, Dict[str, Any]]] = {}
        self._key_locks: Dict[Tuple[str, str, str], threading.Lock] = {}
        self._translations: Dict[Tuple[str, ...], Dict[str, Any]] = {}

    @property
    def store(self):
        if self._store is None:
            from src.rootcause.store import V5Store

            self._store = V5Store(self._root())
        return self._store

    def _root(self) -> Path:
        from src.rootcause.store import DEFAULT_ROOT

        return Path(getattr(self.reports, "spec", {}).get("store_root") or DEFAULT_ROOT)

    def available(self) -> bool:
        return (self.reports.dataset in ("v5", "demo") and self.reports.available()
                and (self._store is not None or (self._root() / "telemetry.parquet").exists()))

    def cached(self, meter: str, time: str, lang: str) -> Optional[Dict[str, Any]]:
        """A repeatable answer for this language; a retry may replace a fallback."""
        key = (meter, _utc_anchor(time).isoformat())
        with self._lock:
            hit = self._verdicts.get(key, {}).get(lang)
            return hit if hit and hit["source"] != "rule_fallback" else None

    def report_result(self, meter: str, time: str, investigation_lang: Optional[str] = None,
                      report_lang: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """A completed investigation for the report; never runs the investigator again.

        With ``report_lang``, the investigation run in that language is preferred; otherwise the
        latest one is translated into it (one short model request, cached).
        """
        key = (meter, _utc_anchor(time).isoformat())
        with self._lock:
            results = self._verdicts.get(key, {})
            if investigation_lang is not None:
                return results.get(investigation_lang)
            if report_lang is not None and report_lang in results:
                return results[report_lang]
            latest = next(reversed(results.values()), None)
        if latest is None or report_lang is None or latest.get("lang") in (None, report_lang):
            return latest
        tkey = (*key, report_lang, json.dumps(latest, sort_keys=True, default=str))
        with self._lock:
            hit = self._translations.get(tkey)
        if hit is None:
            from src.rootcause.investigator import translate_verdict

            hit = translate_verdict(latest, report_lang, [self.client, *self.fallback_clients])
            with self._lock:
                self._translations[tkey] = hit
        return hit

    def investigate(self, meter: str, time: str, lang: str) -> Dict[str, Any]:
        from src.data_gen.v5.causes import LABEL_FAMILY
        from src.rootcause.investigator import CaseContext, investigate

        hit = self.cached(meter, time, lang)
        if hit is not None:
            return hit
        if not self.store.has_meter(meter):
            raise UnknownMeter(f"Unknown meter {meter!r}.")
        anchor = _utc_anchor(time)
        key = (meter, anchor.isoformat())
        with self._lock:
            key_lock = self._key_locks.setdefault((*key, lang), threading.Lock())
        with key_lock:  # one investigation per episode at a time; other episodes are not blocked
            hit = self.cached(meter, time, lang)
            if hit is not None:
                return hit
            rep = self.reports.report_dict(meter, time, lang)
            label = rep["section_1_verdict"]["final_label_25"]
            if label not in LABEL_FAMILY:
                raise OutOfFamily(OUT_OF_SCOPE)
            ctx = CaseContext(meter=meter, anchor=anchor, predicted_label=label, report=_compact_report(rep),
                              lang=lang, episode_key=f"{meter}@{key[1]}")
            v = investigate(ctx, self.store, self.client, cache=self.cache,
                            fallback_clients=self.fallback_clients).to_dict()
            v["lang"] = lang
            if lang != "en":
                from src.rootcause.verdict import describe

                v["cause_description"] = describe(v.get("cause"), lang)
                if v.get("runner_up"):
                    v["runner_up_description"] = describe(v["runner_up"], lang)
                m = re.fullmatch(r"Rule baseline: the evidence supports (\S+) most, then (\S+)\.", v.get("explanation") or "")
                if m and lang == "fr":
                    v["explanation"] = f"Règles de référence : les éléments soutiennent surtout {m[1]}, puis {m[2]}."
            with self._lock:
                results = self._verdicts.setdefault(key, {})
                results.pop(lang, None)
                results[lang] = v  # reports can include the latest result even when AI fell back
        return v


class LazyMonitor:
    """Builds the v5 day replay on first use, so the server starts instantly."""

    def __init__(self, speed: float = 30.0, start_minute: int = 6 * 60):
        self.speed, self.start_minute = speed, start_minute
        self._replay = None
        self._lock = threading.Lock()

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        with self._lock:
            if self._replay is None:
                from src.monitor.replay import DayReplay

                self._replay = DayReplay.load(speed=self.speed, start_minute=self.start_minute)
        return getattr(self._replay, name)


MONITOR_GET = {"/api/feeders", "/api/dashboard", "/api/monitoring/live", "/api/alerts", "/api/xai",
               "/api/reports", "/api/reports/csv", "/api/replay-classes", "/api/replay/frame", "/api/replay/catalog"}
MONITOR_POST = {"/api/alerts/mark-read", "/api/replay-episode"}
REPLAY_POSITION = {"/api/xai", "/api/reports", "/api/reports/csv", "/api/replay-episode"}
SESSION_COOKIE = "em_session"
LOGIN_PAGE = PROJECT_ROOT / "frontend" / "login.html"
#: Reachable without a session: only the login page and the sign-in request it sends.
PUBLIC_PATHS = {"/login", "/api/login"}
#: At this AI confidence the work order is issued automatically, without an engineer decision.
AUTO_CONFIDENCE = 1.0
CASE_POST = {"/api/login", "/api/logout", "/api/case/decision", "/api/case/fix", "/api/users"}


def _safe_next(value: str) -> str:
    """Only same-site paths after login, never another host.

    Control characters are refused because browsers delete tabs and newlines while parsing a URL,
    which would turn "/<TAB>/evil.example" into the protocol-relative "//evil.example".
    """
    if (not value.startswith("/") or value.startswith("//") or "\\" in value
            or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)):
        return "/frontend/"
    parts = urlsplit(value)
    return value if not parts.scheme and not parts.netloc else "/frontend/"


class Handler(SimpleHTTPRequestHandler):
    backend: Optional[ReportBackend] = None
    rc_backend: Optional[RootCauseBackend] = None
    monitor: Any = None
    replay: Optional[ReplayArchive] = None
    #: Engineer accounts, sessions and case decisions. None (tests only) disables sign-in.
    governance: Optional[GovernanceStore] = None
    _case_ctx: Dict[Tuple[str, str], Dict[str, Any]] = {}
    _case_ctx_lock = threading.Lock()

    def send_head(self) -> Optional[BinaryIO]:
        """Serve only console assets; the repository also contains server secrets."""
        try:
            path = Path(self.translate_path(self.path)).resolve().relative_to(Path(self.directory).resolve())
        except (OSError, RuntimeError, ValueError):
            path = None
        if path is None or not any(path.is_relative_to(directory) for directory in STATIC_DIRS):
            self.send_error(HTTPStatus.NOT_FOUND)
            return None
        self._revalidate = True
        return super().send_head()

    def end_headers(self) -> None:
        # Console files change with every pull: make browsers check for a newer copy on each load
        # (a 304 when unchanged) instead of running a stale index.html or app.js.
        if getattr(self, "_revalidate", False):
            self.send_header("Cache-Control", "no-cache")
            self._revalidate = False
        super().end_headers()

    def _send(self, status: int, ctype: str, body: str) -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    # ── sign-in ──────────────────────────────────────────────────────────────
    def _session_token(self) -> Optional[str]:
        cookie = http.cookies.SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie") or "")
        except http.cookies.CookieError:
            return None
        morsel = cookie.get(SESSION_COOKIE)
        return morsel.value if morsel else None

    def _user(self) -> Optional[User]:
        if not hasattr(self, "_cached_user"):
            g = self.governance
            self._cached_user = g.session_user(self._session_token()) if g else None
        return self._cached_user

    def _gate(self, path: str) -> bool:
        """True if the request may go on; otherwise answers 401 (API) or redirects to the login page."""
        if self.governance is None or path in PUBLIC_PATHS or self._user() is not None:
            return True
        if path.startswith("/api/"):
            self._send(HTTPStatus.UNAUTHORIZED, "text/plain; charset=utf-8", "Sign in first.")
        else:
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", "/login?" + urlencode({"next": self.path}))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
        return False

    def _login_page(self) -> None:
        if self._user() is not None:
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", _safe_next((parse_qs(urlparse(self.path).query).get("next") or ["/frontend/"])[0]))
            self.end_headers()
            return
        self._send(HTTPStatus.OK, "text/html; charset=utf-8", LOGIN_PAGE.read_text(encoding="utf-8"))

    def _set_session_cookie(self, token: str, max_age: int) -> None:
        self.send_header("Set-Cookie", f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}")

    def _login(self, body: Any) -> None:
        g = self.governance
        if g is None:
            self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", "Sign-in is not enabled.")
            return
        body = body if isinstance(body, dict) else {}
        user = g.authenticate(str(body.get("username") or ""), str(body.get("password") or ""))
        if user is None:
            self._send(HTTPStatus.UNAUTHORIZED, "text/plain; charset=utf-8", "Incorrect username or password.")
            return
        data = json.dumps({"username": user.username,
                           "next": _safe_next(str(body.get("next") or "/frontend/"))}).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self._set_session_cookie(g.create_session(user), SESSION_HOURS * 3600)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _logout(self) -> None:
        if self.governance is not None:
            self.governance.end_session(self._session_token())
        data = b'{"ok": true}'
        self.send_response(HTTPStatus.OK)
        self._set_session_cookie("", 0)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802 (stdlib naming)
        self.__dict__.pop("_cached_user", None)
        url = urlparse(self.path)
        if url.path == "/login":
            self._login_page()
            return
        if not self._gate(url.path):
            return
        if url.path == "/":
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", "/frontend/")
            self.end_headers()
            return
        if url.path == "/api/health":
            b = self.backend
            rc = self.rc_backend
            rc_available = bool(rc and rc.available())
            self._send(HTTPStatus.OK, "application/json", json.dumps({
                "ok": True,
                "reports": bool(b and b.available()),
                "dataset": b.dataset if b else None,
                "langs": list(LANGS),
                "root_cause": rc_available,
                "llm": rc_available and rc.client is not None,
            }))
            return
        if url.path == "/api/report":
            self._report(parse_qs(url.query))
            return
        if url.path == "/api/root_cause":
            self._root_cause(parse_qs(url.query))
            return
        if url.path == "/api/users":
            self._users(None)
            return
        if url.path in ("/api/me", "/api/cases", "/api/case", "/api/work_order", "/api/decision_log",
                        "/api/decision_log/csv"):
            self._case_get(url.path, parse_qs(url.query))
            return
        if url.path in MONITOR_GET:
            self._monitor(url.path, parse_qs(url.query, keep_blank_values=True), None)
            return
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802 (stdlib naming)
        self.__dict__.pop("_cached_user", None)
        url = urlparse(self.path)
        if url.path not in MONITOR_POST and url.path not in CASE_POST:
            self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", "Unknown endpoint.")
            return
        if not self._gate(url.path):
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(min(length, 65536)) if length else b""
        try:
            body = json.loads(raw.decode("utf-8")) if raw else None
        except ValueError:
            body = None
        if url.path == "/api/login":
            self._login(body)
        elif url.path == "/api/logout":
            self._logout()
        elif url.path == "/api/users":
            self._users(body)
        elif url.path in CASE_POST:
            self._case_post(url.path, body)
        else:
            self._monitor(url.path, parse_qs(url.query, keep_blank_values=True), body)

    def _json(self, payload: Any) -> None:
        self._send(HTTPStatus.OK, "application/json; charset=utf-8", json.dumps(_no_nan(payload), default=str))

    def _monitor(self, path: str, qs: Dict[str, Any], body: Optional[Dict[str, Any]]) -> None:
        def q(name: str, default: str = "") -> str:
            return (qs.get(name) or [default])[0]

        use_replay = path in ("/api/replay/frame", "/api/replay/catalog") or (path in REPLAY_POSITION and "seq" in qs)
        mon = self.replay if use_replay else self.monitor
        if mon is None:
            self._send(HTTPStatus.SERVICE_UNAVAILABLE, "text/plain; charset=utf-8",
                       "Live monitoring needs the v5 dataset: python -m src.geo.serve --dataset v5")
            return

        try:
            position = {"seq": int(q("seq", "0"))} if use_replay else {}
            if path == "/api/replay/catalog":
                self._json(mon.catalog())
            elif path == "/api/replay/frame":
                self._json(mon.frame(**position))
            elif path == "/api/feeders":
                self._json(mon.feeders_info())
            elif path == "/api/dashboard":
                days = int(q("days", "0") or 0)
                self._json(mon.dashboard(days=days, feeder_id=q("feeder_id", "ALL")))
            elif path == "/api/monitoring/live":
                self._json(mon.live(feeder_id=q("feeder_id", "ALL"), meter_id=q("meter_id") or None,
                                    switch_meter=q("switch_meter", "false").lower() == "true"))
            elif path == "/api/alerts":
                self._json(mon.alerts(severity=q("severity", "ALL")))
            elif path == "/api/xai":
                self._xai(mon, q("alert_id"), q("lang", "en"), **position)
            elif path == "/api/reports":
                self._json(mon.reports(**position))
            elif path == "/api/reports/csv":
                data = mon.reports_csv(**position).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="powersense_audit_log.csv"')
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            elif path == "/api/replay-classes":
                self._json({"classes": mon.replay_classes()})
            elif path == "/api/alerts/mark-read":
                self._json({"marked": mon.mark_read()})
            elif path == "/api/replay-episode":
                if not isinstance(body, dict) or not body.get("label"):
                    self._send(HTTPStatus.BAD_REQUEST, "text/plain; charset=utf-8", "Body must be {\"label\": ...}.")
                    return
                if use_replay:
                    position["index"] = int(q("index", "0"))
                    if body.get("alert_id"):
                        position["alert_id"] = str(body["alert_id"])
                self._json(mon.replay_episode(str(body["label"]), **position))
        except ReplayUnavailable as exc:
            self._send(HTTPStatus.SERVICE_UNAVAILABLE, "text/plain; charset=utf-8", str(exc))
        except KeyError as exc:
            self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", str(exc).strip("'\""))
        except (ValueError, OverflowError) as exc:
            self._send(HTTPStatus.BAD_REQUEST, "text/plain; charset=utf-8", f"Bad request: {exc}")
        except Exception as exc:  # noqa: BLE001 - report the failure to the operator
            logger.exception("monitor endpoint %s failed", path)
            self._send(HTTPStatus.INTERNAL_SERVER_ERROR, "text/plain; charset=utf-8",
                       f"Monitoring failed: {type(exc).__name__}")

    def _xai(self, mon: Any, alert_id: str, lang: str, **position: int) -> None:
        from src.monitor.replay import xai_view

        lang = lang if lang in LANGS else "en"
        alert = mon.alert(alert_id, **position) if alert_id else mon.latest_alert(**position)
        if alert is None:
            self._json({"title": "", "subtitle": "", "top_features": [], "actions": [], "alert_id": None})
            return
        b = self.backend
        if b is None or not b.available():
            self._send(HTTPStatus.SERVICE_UNAVAILABLE, "text/plain; charset=utf-8",
                       "No deployed escalator. Run: python -m src.models.build_report_bundle --dataset v5")
            return
        report = b.report_dict(alert["meter_id"], alert["report_time"], lang)
        self._json(xai_view(alert, report, lang, history=getattr(b, "history_of", lambda _: None)(alert["meter_id"])))

    def _root_cause(self, qs: Dict[str, Any]) -> None:
        rc = self.rc_backend
        meter = (qs.get("meter") or [""])[0]
        time = (qs.get("time") or [""])[0]
        lang = (qs.get("lang") or ["en"])[0]
        if rc is None or not rc.available():
            self._send(HTTPStatus.SERVICE_UNAVAILABLE, "text/plain; charset=utf-8",
                       "Root-cause investigation needs the v5 dataset: python -m src.geo.serve --dataset v5")
            return
        if not meter or not time or lang not in LANGS:
            self._send(HTTPStatus.BAD_REQUEST, "text/plain; charset=utf-8",
                       f"Required: meter, time (ISO). Optional: lang in {LANGS}.")
            return
        try:
            _utc_anchor(time)
        except ValueError:
            self._send(HTTPStatus.BAD_REQUEST, "text/plain; charset=utf-8", "time must be an ISO timestamp.")
            return
        try:
            verdict = rc.investigate(meter, time, lang)
        except OutOfFamily as exc:
            self._send(HTTPStatus.UNPROCESSABLE_ENTITY, "text/plain; charset=utf-8", str(exc))
            return
        except UnknownMeter as exc:
            self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - report the failure to the operator
            logger.exception("root-cause investigation failed")
            self._send(HTTPStatus.INTERNAL_SERVER_ERROR, "text/plain; charset=utf-8",
                       f"Root-cause investigation failed: {type(exc).__name__}")
            return
        self._send(HTTPStatus.OK, "application/json; charset=utf-8", json.dumps(_no_nan(verdict), default=str))

    def _report(self, qs: Dict[str, Any]) -> None:
        b = self.backend
        meter = (qs.get("meter") or [""])[0]
        time = (qs.get("time") or [""])[0]
        lang = (qs.get("lang") or ["en"])[0]
        fmt = (qs.get("format") or ["html"])[0]
        investigation_lang = (qs.get("investigation_lang") or [None])[0]
        if b is None or not b.available():
            self._send(HTTPStatus.SERVICE_UNAVAILABLE, "text/plain; charset=utf-8",
                       "No deployed escalator. Run: python -m src.models.build_report_bundle --dataset "
                       + (b.dataset if b else "v5"))
            return
        if (not meter or not time or lang not in LANGS or fmt not in FORMATS
                or (investigation_lang is not None and investigation_lang not in LANGS)):
            self._send(HTTPStatus.BAD_REQUEST, "text/plain; charset=utf-8",
                       f"Required: meter, time (ISO). Optional: lang and investigation_lang in {LANGS}, format in {FORMATS}.")
            return
        try:
            _utc_anchor(time)
        except ValueError:
            self._send(HTTPStatus.BAD_REQUEST, "text/plain; charset=utf-8", "time must be an ISO timestamp.")
            return
        rc_verdict = None
        include_investigation = investigation_lang is not None or (qs.get("root_cause") or ["0"])[0] == "1"
        if include_investigation and self.rc_backend is not None:
            rc_verdict = self.rc_backend.report_result(meter, time, investigation_lang, report_lang=lang)
        if investigation_lang is not None and rc_verdict is None:
            self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8",
                       "This investigation is no longer available. Run it again to include it in the report.")
            return
        try:
            ctype, body = b.report(meter, time, lang, fmt, root_cause=rc_verdict)
        except KeyError as exc:
            self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - report the failure to the operator
            logger.exception("report failed")
            self._send(HTTPStatus.INTERNAL_SERVER_ERROR, "text/plain; charset=utf-8", f"Report failed: {exc}")
            return
        self._record_report_opened(meter, time, (qs.get("alert_id") or [None])[0])
        if fmt == "html" and (qs.get("print") or ["0"])[0] == "1":
            # PDF export: the browser prints the same page (Save as PDF), so nothing is converted.
            body = body.replace("</body></html>", PRINT_SCRIPT + "</body></html>", 1)
        self._send(HTTPStatus.OK, ctype, body)

    # ── engineer validation ──────────────────────────────────────────────────
    def _case_context(self, meter: str, time: str) -> Dict[str, Any]:
        """The episode the engineer report shows for this alert: id, AI verdict, confidence and urgency."""
        if self.backend is None or not self.backend.available():
            raise CaseError("Reports are not available on this server.")
        key = (meter, _utc_anchor(time).isoformat())
        with self._case_ctx_lock:
            hit = self._case_ctx.get(key)
        if hit is None:
            rep = self.backend.report_dict(meter, time, "en")
            s1 = rep.get("section_1_verdict") or {}
            hit = {"episode_id": rep["episode_id"], "meter_id": rep.get("meter_id", meter),
                   "incident_timestamp": str(rep.get("timestamp") or key[1]), "ai_label": s1.get("final_label_25"),
                   "ai_confidence": s1.get("confidence"),
                   "ai_urgency": ((rep.get("technician") or {}).get("severity") or {}).get("urgency")}
            with self._case_ctx_lock:
                self._case_ctx[key] = hit
        return hit

    def _record_report_opened(self, meter: str, time: str, alert_id: Optional[str]) -> None:
        user = self._user()
        if self.governance is None or user is None:
            return
        try:
            ctx = self._case_context(meter, time)
            self.governance.mark_report_opened(**ctx, alert_id=alert_id, user=user)
        except Exception:  # noqa: BLE001 - the report itself was served; never fail it over the audit row
            logger.exception("could not record that the engineer report was opened")

    @staticmethod
    def _is_auto(ctx: Dict[str, Any]) -> bool:
        """A diagnosis at exactly 100 % AI confidence needs no engineer decision."""
        conf = ctx.get("ai_confidence")
        return conf is not None and float(conf) >= AUTO_CONFIDENCE

    def _auto_issue(self, ctx: Dict[str, Any], lang: str, alert_id: Optional[str]) -> None:
        from src.governance.work_order import ai_fix_text, build_content

        case = self.governance.case(ctx["episode_id"]) or {}
        if case.get("decision"):
            return
        content = build_content(meter_id=ctx["meter_id"], episode_id=ctx["episode_id"],
                                incident_timestamp=ctx["incident_timestamp"], ai_label=ctx["ai_label"],
                                ai_urgency=ctx["ai_urgency"], decision={"decision": "CONFIRM"})
        self.governance.auto_issue(**ctx, alert_id=alert_id, fix_text=ai_fix_text(ctx["ai_label"], lang), content=content)

    def _case_view(self, ctx: Dict[str, Any], lang: str) -> Dict[str, Any]:
        from src.governance.work_order import ai_fix_text, label_name, label_options

        case = self.governance.case(ctx["episode_id"]) or {}
        dec = case.get("decision")
        out = {
            "episode_id": ctx["episode_id"], "meter_id": ctx["meter_id"], "incident_timestamp": ctx["incident_timestamp"],
            "status": case.get("status", "NEW"),
            "ai": {"label": ctx["ai_label"], "name": label_name(ctx["ai_label"], lang), "confidence": ctx["ai_confidence"]},
            "report_opened_at": case.get("report_opened_at"), "report_opened_by": case.get("report_opened_by_name"),
            "decision": None, "fix": None, "work_order": case.get("work_order"),
            "labels": label_options(lang), "reason_codes": list(DISMISS_REASONS), "fix_template": None,
            "auto": self._is_auto(ctx),
        }
        if dec:
            corrected = dec.get("corrected_label")
            out["decision"] = {
                "decision": dec["decision"], "by": dec["engineer_name"], "at": dec["decided_at"],
                "comment": dec["comment"], "reason_code": dec["reason_code"], "corrected_label": corrected,
                "corrected_name": (dec.get("corrected_other") if corrected == OTHER_LABEL
                                   else label_name(corrected, lang) if corrected else None),
            }
            if dec.get("final_fix_text") is not None:
                out["fix"] = {"text": dec["final_fix_text"], "mode": dec["fix_mode"], "by": dec["fix_engineer_name"],
                              "at": dec["fix_submitted_at"], "ai_text": dec["ai_fix_text"]}
            elif dec["decision"] != "DISMISS":
                # Shown in the console language; the stored ai_fix_text (decision language) decides kept/edited.
                label = corrected if dec["decision"] == "RECTIFY" else ctx["ai_label"]
                out["fix_template"] = ai_fix_text(label, lang) if label != OTHER_LABEL else ""
        return out

    def _case_args(self, src: Dict[str, Any]) -> Tuple[str, str, str]:
        meter, time = str(src.get("meter") or ""), str(src.get("time") or "")
        lang = str(src.get("lang") or "en")
        if not meter or not time or lang not in LANGS:
            raise CaseError(f"Required: meter, time (ISO). Optional: lang in {LANGS}.")
        _utc_anchor(time)
        return meter, time, lang

    def _case_get(self, path: str, qs: Dict[str, Any]) -> None:
        g, user = self.governance, self._user()
        if g is None or user is None:
            self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", "Sign-in is not enabled.")
            return
        if path == "/api/me":
            self._json({"username": user.username, "full_name": user.full_name, "role": user.role})
            return
        if path in ("/api/decision_log", "/api/decision_log/csv"):
            self._decision_log(path, {k: v[0] for k, v in qs.items() if v})
            return
        if path == "/api/cases":
            self._json({"cases": g.statuses()})
            return
        q = {k: v[0] for k, v in qs.items() if v}
        if path == "/api/work_order":
            from src.governance.work_order import WO_LANGS, render_work_order_html

            lang = q.get("lang", "en")
            content = g.work_order(q.get("episode", ""))
            if content is None or lang not in WO_LANGS:
                self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", "No work order for this episode.")
                return
            self._send(HTTPStatus.OK, "text/html; charset=utf-8", render_work_order_html(content, lang))
            return
        try:
            meter, time, lang = self._case_args(q)
            ctx = self._case_context(meter, time)
            if self._is_auto(ctx):
                self._auto_issue(ctx, lang, q.get("alert_id") or None)
            self._json(self._case_view(ctx, lang))
        except (CaseError, ValueError) as exc:
            self._send(HTTPStatus.BAD_REQUEST, "text/plain; charset=utf-8", str(exc))
        except KeyError as exc:
            self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", str(exc).strip("'\""))

    def _users(self, body: Any) -> None:
        """Accounts, for administrators only: GET lists them, POST (``body`` not None) creates one."""
        g, user = self.governance, self._user()
        if g is None or user is None:
            self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", "Sign-in is not enabled.")
            return
        if not user.is_admin:
            self._send(HTTPStatus.FORBIDDEN, "text/plain; charset=utf-8", "Only an administrator can manage accounts.")
            return
        if body is None and self.command == "GET":
            self._json({"users": g.list_users()})
            return
        body = body if isinstance(body, dict) else {}
        full_name = str(body.get("full_name") or "").strip()
        if not full_name:
            self._send(HTTPStatus.BAD_REQUEST, "text/plain; charset=utf-8",
                       "A full name is required: the decision log names who made each decision.")
            return
        try:
            created = g.create_user(str(body.get("username") or ""), str(body.get("password") or ""), full_name,
                                    role=str(body.get("role") or "engineer"), created_by=user)
        except ValueError as exc:
            status = HTTPStatus.CONFLICT if "already taken" in str(exc) else HTTPStatus.BAD_REQUEST
            self._send(status, "text/plain; charset=utf-8", str(exc))
            return
        logger.info("account %r (%s) created by %r", created.username, created.role, user.username)
        self._send(HTTPStatus.CREATED, "application/json; charset=utf-8",
                   json.dumps({"username": created.username, "full_name": created.full_name, "role": created.role}))

    def _decision_log(self, path: str, q: Dict[str, str]) -> None:
        """Every engineer decision with who made it and when; the CSV keeps the raw UTC values."""
        from src.governance.store import LOG_COLUMNS
        from src.governance.work_order import label_name

        g = self.governance
        try:
            rows = g.decision_log(operator=q.get("operator") or None, action=q.get("action") or None)
        except CaseError as exc:
            self._send(HTTPStatus.BAD_REQUEST, "text/plain; charset=utf-8", str(exc))
            return
        if path.endswith("/csv"):
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=LOG_COLUMNS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
            data = ("\ufeff" + buf.getvalue()).encode("utf-8")  # BOM: Excel opens accented names correctly
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="energymind_decision_log.csv"')
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return
        lang = q.get("lang") if q.get("lang") in LANGS else "en"

        def name(label: Optional[str]) -> Optional[str]:
            try:
                return label_name(label, lang) if label else None
            except Exception:  # noqa: BLE001 - an unknown code is still shown as the code
                return label
        for r in rows:
            r["ai_name"] = name(r["ai_label"])
            r["corrected_name"] = (r["corrected_other"] if r["corrected_label"] == OTHER_LABEL
                                   else name(r["corrected_label"]))
        self._json({"events": rows, "operators": g.decision_log_operators()})

    def _case_post(self, path: str, body: Any) -> None:
        from src.governance.work_order import WO_LANGS, ai_fix_text, build_content

        g, user = self.governance, self._user()
        if g is None or user is None:
            self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", "Sign-in is not enabled.")
            return
        body = body if isinstance(body, dict) else {}
        try:
            meter, time, lang = self._case_args(body)
            ctx = self._case_context(meter, time)
            if self._is_auto(ctx):
                raise CaseConflict("This case was handled automatically: the AI confidence is 100 %.")
            if path == "/api/case/decision":
                decision = str(body.get("decision") or "").upper()
                corrected = body.get("corrected_label")
                fix_label = corrected if decision == "RECTIFY" else ctx["ai_label"]
                g.decide(ctx["episode_id"], user, decision, ai_fix_text=ai_fix_text(fix_label, lang),
                         corrected_label=corrected, corrected_other=body.get("corrected_other"),
                         reason_code=body.get("reason_code"), comment=body.get("comment"))
            else:
                case = g.case(ctx["episode_id"]) or {}
                dec = case.get("decision") or {}
                if not dec or dec.get("decision") == "DISMISS":
                    raise CaseConflict("Confirm or rectify the diagnosis before choosing the fix.")
                content = build_content(meter_id=ctx["meter_id"], episode_id=ctx["episode_id"],
                                        incident_timestamp=ctx["incident_timestamp"], ai_label=ctx["ai_label"],
                                        ai_urgency=ctx["ai_urgency"], decision=dec)
                label = dec.get("corrected_label") if dec.get("decision") == "RECTIFY" else ctx["ai_label"]
                g.submit_fix(ctx["episode_id"], user, str(body.get("final_fix_text") or ""), content,
                             ai_fix_variants=[ai_fix_text(label, l) for l in WO_LANGS])
            self._json(self._case_view(ctx, lang))
        except CaseConflict as exc:
            self._send(HTTPStatus.CONFLICT, "text/plain; charset=utf-8", str(exc))
        except (CaseError, ValueError) as exc:
            self._send(HTTPStatus.BAD_REQUEST, "text/plain; charset=utf-8", str(exc))
        except KeyError as exc:
            self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", str(exc).strip("'\""))

    def log_message(self, fmt: str, *args: Any) -> None:
        if args and "/api/" in str(args[0]):  # send_error passes an HTTPStatus, not the request line
            logger.info("%s", fmt % args)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dataset", default=None,
                   help="dataset whose operational day the map shows (default: the one data/geo was built from)")
    p.add_argument("--port", type=int, default=8777)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--replay-speed", type=float,
                   help="PowerSense console: data seconds replayed per wall second (default 60)")
    p.add_argument("--keep-cases", action="store_true",
                   help="demo dataset: keep engineer decisions and work orders from earlier runs "
                        "(by default the demo starts with none, so every case can be decided live)")
    args = p.parse_args()
    if args.replay_speed is not None and (not math.isfinite(args.replay_speed) or args.replay_speed <= 0):
        p.error("--replay-speed must be a positive finite number")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    dataset = args.dataset or default_dataset()
    from src.governance.seed import ensure_demo_admin, ensure_demo_user

    Handler.governance = GovernanceStore()
    ensure_demo_user(Handler.governance)
    ensure_demo_admin(Handler.governance)
    if dataset == "demo" and not args.keep_cases:
        removed = Handler.governance.reset_cases()
        if removed:
            logger.info("Demo start: forgot %d engineer case(s) from earlier runs (--keep-cases keeps them).", removed)
    Handler.backend = ReportBackend(dataset)
    Handler.rc_backend = RootCauseBackend(Handler.backend)
    if dataset == "v5":
        Handler.monitor = LazyMonitor(speed=args.replay_speed or 30.0)
        Handler.replay = ReplayArchive(speed=args.replay_speed or 60.0)
        logger.info("PowerSense console: http://%s:%d/frontend/", args.host, args.port)
    elif dataset == "demo":
        from src.monitor.build_demo import DEMO_REPLAY_PATH

        Handler.replay = ReplayArchive(DEMO_REPLAY_PATH, speed=args.replay_speed or 60.0)
        logger.info("PowerSense console: http://%s:%d/frontend/", args.host, args.port)
    handler = partial(Handler, directory=str(PROJECT_ROOT))
    srv = ThreadingHTTPServer((args.host, args.port), handler)
    rc = Handler.rc_backend
    providers = ", ".join(getattr(c, "name", f"{c.provider}/{c.model}")
                          for c in (rc.client, *rc.fallback_clients) if c is not None)
    logger.info("Sign in at http://%s:%d/login", args.host, args.port)
    logger.info("Serving %s at http://%s:%d/web/ (reports: %s, root cause: %s, LLM: %s)", PROJECT_ROOT, args.host,
                args.port, "on" if Handler.backend.available() else "off, no deployed escalator",
                "on" if rc.available() else "off", providers or "none (rule baseline)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
