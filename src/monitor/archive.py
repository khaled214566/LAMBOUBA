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
        return alert_view(episode, episode, timestamp)

    def frame(self, seq: int) -> Dict[str, Any]:
        with closing(self._connect()) as db:
            minute = self._minute(db, seq)
            frame = json.loads(minute["payload"])
            # Include resolutions from the preceding minute as well as active alerts.
            alerts = db.execute("""
                SELECT * FROM episodes WHERE confirmed_seq <= ? AND end_seq >= ?
                ORDER BY confirmed_seq, id
            """, (seq, seq - 1))
            frame.update(seq=seq, timestamp=minute["timestamp"],
                         alerts=[self._alert(row, seq, minute["timestamp"]) for row in alerts])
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

    def replay_episode(self, label: str, seq: int, index: int = 0) -> Dict[str, Any]:
        with closing(self._connect()) as db:
            timestamp = self._timestamp(db, seq)
            episodes = db.execute("""
                SELECT * FROM episodes WHERE label = ? AND confirmed_seq <= ? ORDER BY confirmed_seq, id
            """, (label, seq)).fetchall()
            if not episodes:
                raise KeyError(f"No confirmed episode of {label!r} at this replay minute")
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
