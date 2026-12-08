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
from urllib.parse import parse_qs, urlparse

import pandas as pd

from src.data.config import MODELS_DIR, PROJECT_ROOT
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


class Handler(SimpleHTTPRequestHandler):
    backend: Optional[ReportBackend] = None
    rc_backend: Optional[RootCauseBackend] = None
    monitor: Any = None
    replay: Optional[ReplayArchive] = None

    def send_head(self) -> Optional[BinaryIO]:
        """Serve only console assets; the repository also contains server secrets."""
        try:
            path = Path(self.translate_path(self.path)).resolve().relative_to(Path(self.directory).resolve())
        except (OSError, RuntimeError, ValueError):
            path = None
        if path is None or not any(path.is_relative_to(directory) for directory in STATIC_DIRS):
            self.send_error(HTTPStatus.NOT_FOUND)
            return None
        return super().send_head()

    def _send(self, status: int, ctype: str, body: str) -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802 (stdlib naming)
        url = urlparse(self.path)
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
        if url.path in MONITOR_GET:
            self._monitor(url.path, parse_qs(url.query, keep_blank_values=True), None)
            return
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802 (stdlib naming)
        url = urlparse(self.path)
        if url.path not in MONITOR_POST:
            self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", "Unknown endpoint.")
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(min(length, 65536)) if length else b""
        try:
            body = json.loads(raw.decode("utf-8")) if raw else None
        except ValueError:
            body = None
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
        self._json(xai_view(alert, b.report_dict(alert["meter_id"], alert["report_time"], lang), lang))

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
        if fmt == "html" and (qs.get("print") or ["0"])[0] == "1":
            # PDF export: the browser prints the same page (Save as PDF), so nothing is converted.
            body = body.replace("</body></html>", PRINT_SCRIPT + "</body></html>", 1)
        self._send(HTTPStatus.OK, ctype, body)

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
    args = p.parse_args()
    if args.replay_speed is not None and (not math.isfinite(args.replay_speed) or args.replay_speed <= 0):
        p.error("--replay-speed must be a positive finite number")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    dataset = args.dataset or default_dataset()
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
    logger.info("Serving %s at http://%s:%d/web/ (reports: %s, root cause: %s, LLM: %s)", PROJECT_ROOT, args.host,
                args.port, "on" if Handler.backend.available() else "off, no deployed escalator",
                "on" if rc.available() else "off", providers or "none (rule baseline)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
