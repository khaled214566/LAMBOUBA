"""Read one minute of the prepared v5 test replay at a time."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from statistics import median
from typing import Any, Dict, Optional

from src.monitor.replay import CACHE_DIR, SIGNAL_BY_TIER1, _r, alert_view, audit_csv, audit_row

REPLAY_PATH = CACHE_DIR / "test_replay.sqlite3"
BUILD_COMMAND = "python -m src.monitor.build_replay"


class ReplayUnavailable(RuntimeError):
    pass


class ReplayArchive:
    def __init__(self, path: Path = REPLAY_PATH, speed: float = 60.0):
        self.path = path
        self.interval_ms = 60_000 / speed
        self._has_incidents: Optional[bool] = None

    def _connect(self) -> sqlite3.Connection:
        try:
            db = sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=ro", uri=True)
        except sqlite3.OperationalError as exc:
            raise ReplayUnavailable(f"Could not open the v5 test replay. Run: {BUILD_COMMAND}") from exc
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _minute(db: sqlite3.Connection, seq: int) -> sqlite3.Row:
        row = db.execute("SELECT timestamp, payload FROM minutes WHERE seq = ?", (seq,)).fetchone()
        if row is None:
            raise KeyError(f"No replay minute {seq}")
        return row

    @staticmethod
    def _timestamp(db: sqlite3.Connection, seq: int) -> str:
        row = db.execute("SELECT timestamp FROM minutes WHERE seq = ?", (seq,)).fetchone()
        if row is None:
            raise KeyError(f"No replay minute {seq}")
        return row["timestamp"]

    @staticmethod
    def _metadata(db: sqlite3.Connection) -> Dict[str, Any]:
        return json.loads(db.execute("SELECT payload FROM metadata").fetchone()["payload"])

    @staticmethod
    def _alert(row: sqlite3.Row, seq: int, timestamp: str) -> Dict[str, Any]:
        episode = json.loads(row["payload"])
        # Do not expose later duration or confidence on a live alert.
        if seq <= row["end_seq"]:
            episode["end"] = timestamp
            episode["duration_min"] = seq - row["start_seq"] + 1
        view = alert_view(episode, episode, timestamp)
        view["kind"] = "meter"
        view["incident_id"] = episode.get("incident_id")
        return view

    @staticmethod
    def _incident(row: sqlite3.Row, seq: int, timestamp: str) -> Dict[str, Any]:
        inc = json.loads(row["payload"])
        live = seq <= row["end_seq"]
        end = timestamp if live else inc["end"]
        duration = seq - row["start_seq"] + 1 if live else inc["duration_min"]
        # Only the meters whose alerts are confirmed by now count as affected.
        members = [mid for cseq, mid in inc["members"] if cseq <= seq]
        n = len({mid.split("@")[0] for mid in members})
        where = inc["scope_id"] if inc["scope_kind"] != "grid" else "grid-wide"
        scope = inc["substation_id"] or "ALL"
        return {
            "id": inc["id"], "kind": "grid", "severity": inc["severity"], "is_read": False,
            "title": f"{inc['pred_label_25']} — {where} · {n} meters affected",
            "description": " · ".join(x for x in (scope, inc["pred_label_tier1"], inc["evidence"],
                                                     "ongoing" if live else f"{duration} min") if x),
            "timestamp": inc["confirmed_at"][11:16], "meter_id": None,
            "feeder_id": inc["feeder_id"], "feeder_ids": inc["feeder_ids"], "substation_id": inc["substation_id"],
            "scope_kind": inc["scope_kind"], "scope_id": inc["scope_id"],
            "label": inc["pred_label_25"], "tier1": inc["pred_label_tier1"], "confidence": None,
            "start": inc["start"], "end": end, "duration_min": duration, "active": live,
            "report_time": inc["confirmed_at"], "rc_eligible": False,
            "affected_meters": n, "member_ids": members, "incident_id": None,
        }

    def _incidents_ready(self, db: sqlite3.Connection) -> bool:
        if self._has_incidents is None:
            self._has_incidents = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='incidents'").fetchone() is not None
        return self._has_incidents

    def frame(self, seq: int) -> Dict[str, Any]:
        with closing(self._connect()) as db:
            minute = self._minute(db, seq)
            frame = json.loads(minute["payload"])
            # Include resolutions from the preceding minute as well as active alerts.
            alerts = db.execute("""
                SELECT * FROM episodes WHERE confirmed_seq <= ? AND end_seq >= ?
                ORDER BY confirmed_seq, id
            """, (seq, seq - 1))
            views = [self._alert(row, seq, minute["timestamp"]) for row in alerts]
            if self._incidents_ready(db):
                views += [self._incident(row, seq, minute["timestamp"]) for row in db.execute("""
                    SELECT * FROM incidents WHERE confirmed_seq <= ? AND end_seq >= ? ORDER BY confirmed_seq, id
                """, (seq, seq - 1))]
            frame.update(seq=seq, timestamp=minute["timestamp"], alerts=views)
            if seq == 0:
                frame["metadata"] = dict(self._metadata(db), interval_ms=self.interval_ms)
            return frame

    def alert(self, alert_id: str, seq: int) -> Dict[str, Any]:
        with closing(self._connect()) as db:
            timestamp = self._timestamp(db, seq)
            row = db.execute("SELECT * FROM episodes WHERE id = ? AND confirmed_seq <= ?", (alert_id, seq)).fetchone()
            if row is None:
                raise KeyError(f"Unknown alert at this replay minute: {alert_id}")
            return self._alert(row, seq, timestamp)

    def latest_alert(self, seq: int) -> Optional[Dict[str, Any]]:
        with closing(self._connect()) as db:
            timestamp = self._timestamp(db, seq)
            row = db.execute("""
                SELECT * FROM episodes WHERE confirmed_seq <= ? ORDER BY confirmed_seq DESC, id DESC LIMIT 1
            """, (seq,)).fetchone()
            return self._alert(row, seq, timestamp) if row else None

    def reports(self, seq: int) -> Dict[str, Any]:
        with closing(self._connect()) as db:
            timestamp = self._timestamp(db, seq)
            rows = db.execute("""
                SELECT * FROM episodes WHERE confirmed_seq <= ? ORDER BY confirmed_seq DESC, id DESC
            """, (seq,))
            return {"reports": [audit_row(self._alert(row, seq, timestamp)) for row in rows]}

    def reports_csv(self, seq: int) -> str:
        return audit_csv(self.reports(seq)["reports"])

    def catalog(self) -> Dict[str, Any]:
        """Every anomaly in the replay a jump can land on: meter alerts not grouped into an incident, and incidents."""
        with closing(self._connect()) as db:
            rows = db.execute("""
                SELECT id, label, start_seq, confirmed_seq, end_seq, payload FROM episodes
                WHERE incident_id IS NULL ORDER BY start_seq, id
            """ if self._incidents_ready(db) else """
                SELECT id, label, start_seq, confirmed_seq, end_seq, payload FROM episodes ORDER BY start_seq, id
            """).fetchall()
            out = []
            for r in rows:
                p = json.loads(r["payload"])
                out.append({"id": r["id"], "kind": "meter", "label": r["label"], "tier1": p["pred_label_tier1"],
                            "where": f"{p['meter_id']} · {p['feeder_id']}", "start": p["start"],
                            "start_seq": r["start_seq"], "confirmed_seq": r["confirmed_seq"], "end_seq": r["end_seq"],
                            "ready_seq": r["confirmed_seq"]})
            if self._incidents_ready(db):
                for r in db.execute("SELECT * FROM incidents ORDER BY start_seq, id"):
                    p = json.loads(r["payload"])
                    out.append({"id": r["id"], "kind": "grid", "label": r["label"], "tier1": p["pred_label_tier1"],
                                "where": f"{p['scope_id']} · {len(p['members'])} meters", "start": p["start"],
                                "start_seq": r["start_seq"], "confirmed_seq": r["confirmed_seq"],
                                "end_seq": r["end_seq"],
                                # its replay chart plots the first meter alert, which may confirm later
                                "ready_seq": max(r["confirmed_seq"], p["members"][0][0])})
        out.sort(key=lambda x: (x["start_seq"], x["id"]))
        return {"entries": out}

    def _episode_row(self, db: sqlite3.Connection, alert_id: str, seq: int) -> sqlite3.Row:
        """The meter episode behind an alert id; for an incident, its first confirmed member."""
        if alert_id.startswith("GRID:") and self._incidents_ready(db):
            inc = db.execute("SELECT payload FROM incidents WHERE id = ?", (alert_id,)).fetchone()
            if inc is None:
                raise KeyError(f"Unknown incident {alert_id!r}")
            members = [m for cseq, m in json.loads(inc["payload"])["members"] if cseq <= seq]
            if not members:
                raise KeyError(f"No meter alert of incident {alert_id!r} is confirmed at this replay minute")
            alert_id = members[0]
        row = db.execute("SELECT * FROM episodes WHERE id = ? AND confirmed_seq <= ?", (alert_id, seq)).fetchone()
        if row is None:
            raise KeyError(f"Alert {alert_id!r} is not confirmed at this replay minute")
        return row

    def replay_episode(self, label: str, seq: int, index: int = 0, alert_id: Optional[str] = None) -> Dict[str, Any]:
        with closing(self._connect()) as db:
            timestamp = self._timestamp(db, seq)
            if alert_id:
                row = self._episode_row(db, alert_id, seq)
                label = row["label"]
            episodes = db.execute("""
                SELECT * FROM episodes WHERE label = ? AND confirmed_seq <= ? ORDER BY confirmed_seq, id
            """, (label, seq)).fetchall()
            if not episodes:
                raise KeyError(f"No confirmed episode of {label!r} at this replay minute")
            if alert_id:
                index = next(i for i, r in enumerate(episodes) if r["id"] == row["id"])
            index %= len(episodes)
            row = episodes[index]
            alert = self._alert(row, seq, timestamp)
            signal = SIGNAL_BY_TIER1.get(alert["tier1"], "voltage_V")
            field = "active_power_kW" if signal == "derived_load_kW" else signal
            peers = [meter for meter, info in self._metadata(db)["meters"].items()
                     if info["feeder_id"] == alert["feeder_id"] and meter != alert["meter_id"]]
            minutes = db.execute("""
                SELECT timestamp, payload FROM minutes WHERE seq BETWEEN ? AND ? ORDER BY seq
            """, (max(0, row["start_seq"] - 10), min(seq, row["end_seq"] + 10)))
            labels, anomaly, normal = [], [], []
            for minute in minutes:
                meters = json.loads(minute["payload"])["meters"]
                labels.append(minute["timestamp"][11:16])
                anomaly.append(meters[alert["meter_id"]][field])
                values = [meters[meter][field] for meter in peers if meters[meter][field] is not None]
                normal.append(_r(median(values)) if values else None)

        return {
            "alert_id": alert["id"], "meter_id": alert["meter_id"], "feeder_id": alert["feeder_id"],
            "signal": signal, "start": alert["start"], "end": alert["end"], "report_time": alert["report_time"],
            "labels": labels, "anomaly_series": anomaly, "normal_series": normal,
            "verdict": label, "tier1": alert["tier1"],
            "confidence": _r(alert["confidence"] * 100, 1) if alert["confidence"] is not None else None,
            "episode_index": index + 1, "episode_count": len(episodes), "rc_eligible": alert["rc_eligible"],
        }
