"""
EnergyMind Tunisia — Console Server with On-Demand Field Reports
================================================================
Serves the repository root exactly like ``python -m http.server`` (so the map
console stays at ``/web/``), and adds one endpoint that builds a technician
report when an operator clicks "Field report":

    GET /api/health
    GET /api/report?meter=MS212-TN-0005&time=2026-11-26T00:01:00Z&lang=fr[&format=html|md|json]

Reports are generated on click, from the deployed white-box escalator and the
same held-out telemetry the map shows. Nothing is pre-rendered and no language
model is called. The detector loads on the first report request, so the
console itself starts instantly.

Usage::

    python -m src.geo.serve                # v4, port 8777
    python -m src.geo.serve --dataset v3 --port 8000
"""

from __future__ import annotations

import argparse
import json
import logging
import threading
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlparse

import pandas as pd

from src.data.config import MODELS_DIR, PROJECT_ROOT

logger = logging.getLogger(__name__)

LANGS = ("en", "fr", "ar")
FORMATS = ("html", "md", "json")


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
        self._cache: Dict[Tuple[str, str, str, str], Tuple[str, str]] = {}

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
        lo, hi = day - self.history, day + pd.Timedelta(days=1)
        frames = []
        for split in ("test_temporal", "test_spatial"):
            df = loader.load_processed_split(split)
            ts = pd.to_datetime(df["event_timestamp"], utc=True)
            frames.append(df.loc[(ts >= lo) & (ts < hi)])
        allrows = pd.concat(frames, ignore_index=True)
        self._by_meter = {m: g for m, g in allrows.groupby("meter_id", sort=False)}
        logger.info("Report backend ready: %d meters, %d rows", len(self._by_meter), len(allrows))

    def report(self, meter: str, time: str, lang: str, fmt: str) -> Tuple[str, str]:
        """Returns (content_type, body)."""
        from src.models.technician_report import render_report_html, render_report_markdown

        key = (meter, time, lang, fmt)
        with self._lock:
            if key in self._cache:
                return self._cache[key]
            self._ensure_loaded()
            if meter not in self._by_meter:
                raise KeyError(f"Unknown meter {meter!r} for dataset {self.dataset}.")
            detail = self._svc.detail_at(self._by_meter[meter], time)
            ep_id = detail["summary"].episode_id
            rep = self._svc.generate_report(ep_id, output_format="json", lang=lang)
            if fmt == "json":
                out = ("application/json; charset=utf-8", json.dumps(rep, indent=2, default=str))
            elif fmt == "md":
                out = ("text/markdown; charset=utf-8", render_report_markdown(rep))
            else:
                out = ("text/html; charset=utf-8", render_report_html(rep))
            self._cache[key] = out
            return out


class Handler(SimpleHTTPRequestHandler):
    backend: Optional[ReportBackend] = None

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
        if url.path == "/api/health":
            b = self.backend
            self._send(HTTPStatus.OK, "application/json", json.dumps({
                "ok": True,
                "reports": bool(b and b.available()),
                "dataset": b.dataset if b else None,
                "langs": list(LANGS),
            }))
            return
        if url.path == "/api/report":
            self._report(parse_qs(url.query))
            return
        super().do_GET()

    def _report(self, qs: Dict[str, Any]) -> None:
        b = self.backend
        meter = (qs.get("meter") or [""])[0]
        time = (qs.get("time") or [""])[0]
        lang = (qs.get("lang") or ["en"])[0]
        fmt = (qs.get("format") or ["html"])[0]
        if b is None or not b.available():
            self._send(HTTPStatus.SERVICE_UNAVAILABLE, "text/plain; charset=utf-8",
                       "No deployed escalator. Run: python -m src.models.build_report_bundle --dataset v4")
            return
        if not meter or not time or lang not in LANGS or fmt not in FORMATS:
            self._send(HTTPStatus.BAD_REQUEST, "text/plain; charset=utf-8",
                       f"Required: meter, time (ISO). Optional: lang in {LANGS}, format in {FORMATS}.")
            return
        try:
            ctype, body = b.report(meter, time, lang, fmt)
        except KeyError as exc:
            self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - report the failure to the operator
            logger.exception("report failed")
            self._send(HTTPStatus.INTERNAL_SERVER_ERROR, "text/plain; charset=utf-8", f"Report failed: {exc}")
            return
        self._send(HTTPStatus.OK, ctype, body)

    def log_message(self, fmt: str, *args: Any) -> None:
        if "/api/" in (args[0] if args else ""):
            logger.info("%s", fmt % args)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dataset", default="v4", help="dataset whose operational day the map shows (default v4)")
    p.add_argument("--port", type=int, default=8777)
    p.add_argument("--host", default="127.0.0.1")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    Handler.backend = ReportBackend(args.dataset)
    handler = partial(Handler, directory=str(PROJECT_ROOT))
    srv = ThreadingHTTPServer((args.host, args.port), handler)
    logger.info("Serving %s at http://%s:%d/web/ (reports: %s)", PROJECT_ROOT, args.host, args.port,
                "on" if Handler.backend.available() else "off, no deployed escalator")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
