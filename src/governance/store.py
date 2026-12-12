"""SQLite store for engineer accounts, sessions, incidents, decisions and work orders.

Case lifecycle (``incidents.status``)::

    NEW ─(engineer report opened)→ REPORT_OPENED ─┬─ CONFIRM ─→ CONFIRMED ─┐
                                                  ├─ RECTIFY ─→ RECTIFIED ─┴─(fix submitted)→ WORK_ORDER_ISSUED
                                                  └─ DISMISS ─→ DISMISSED

Each decision and the fix are submitted once and are final.

Every engineer decision is also written to ``decision_events``, the decision log: one row per action,
naming the operator, the server time (UTC) and what they decided, next to what the AI had told them.
The application only ever inserts into it (triggers refuse UPDATE and DELETE), and ``reset_cases``
leaves it alone. It is not tamper-evident: whoever can write the database file can still change it.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional

from src.data.config import PROJECT_ROOT
from src.models.report_knowledge import CLASS_KNOWLEDGE

DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "governance.db"
SESSION_HOURS = 8
PBKDF2_ITERATIONS = 310_000
MAX_TEXT = 4000

DECISIONS = ("CONFIRM", "RECTIFY", "DISMISS")
#: admin: manages accounts (and may use the console); engineer: uses the console.
ROLES = ("admin", "engineer")
USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,39}$")
MIN_PASSWORD = 8
DISMISS_REASONS = ("sensor_glitch", "data_gap", "wrong_class", "known_maintenance", "other")
OTHER_LABEL = "other"
#: Every class the report knowledge base describes (the replay uses more than the 17 sample-report classes).
RECTIFY_LABELS = tuple(CLASS_KNOWLEDGE)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    is_system INTEGER NOT NULL DEFAULT 0,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    created_at TEXT NOT NULL,
    full_name TEXT,
    role TEXT NOT NULL DEFAULT 'engineer' CHECK (role IN ('admin', 'engineer')),
    created_by INTEGER REFERENCES users (user_id)
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS incidents (
    incident_id INTEGER PRIMARY KEY AUTOINCREMENT,
    episode_id TEXT NOT NULL UNIQUE,
    alert_id TEXT,
    meter_id TEXT NOT NULL,
    incident_timestamp TEXT NOT NULL,
    ai_label TEXT NOT NULL,
    ai_confidence REAL,
    ai_urgency TEXT,
    status TEXT NOT NULL DEFAULT 'NEW'
        CHECK (status IN ('NEW', 'REPORT_OPENED', 'CONFIRMED', 'RECTIFIED', 'WORK_ORDER_ISSUED', 'DISMISSED')),
    report_opened_at TEXT,
    report_opened_by INTEGER REFERENCES users (user_id),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_incidents_meter_time ON incidents (meter_id, incident_timestamp);
CREATE TABLE IF NOT EXISTS engineer_decisions (
    decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id INTEGER NOT NULL UNIQUE REFERENCES incidents (incident_id),
    user_id INTEGER NOT NULL REFERENCES users (user_id),
    ai_label TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('CONFIRM', 'RECTIFY', 'DISMISS')),
    corrected_label TEXT,
    corrected_other TEXT,
    reason_code TEXT,
    comment TEXT,
    decided_at TEXT NOT NULL,
    ai_fix_text TEXT,
    final_fix_text TEXT,
    fix_mode TEXT CHECK (fix_mode IN ('kept', 'edited')),
    fix_user_id INTEGER REFERENCES users (user_id),
    fix_submitted_at TEXT
);
CREATE TABLE IF NOT EXISTS work_orders (
    work_order_id INTEGER PRIMARY KEY AUTOINCREMENT,
    number TEXT UNIQUE,
    incident_id INTEGER NOT NULL UNIQUE REFERENCES incidents (incident_id),
    decision_id INTEGER NOT NULL REFERENCES engineer_decisions (decision_id),
    version INTEGER NOT NULL DEFAULT 1,
    content_json TEXT NOT NULL,
    created_by INTEGER NOT NULL REFERENCES users (user_id),
    created_at TEXT NOT NULL
);
-- Decision log: append-only. Names are copied in, so a row keeps saying who acted even if the account changes.
-- No reference to incidents: the demo forgets its cases at every start, the log keeps them.
CREATE TABLE IF NOT EXISTS decision_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at TEXT NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users (user_id),
    username TEXT NOT NULL,
    operator_name TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('DECISION', 'FIX_SUBMITTED')),
    episode_id TEXT NOT NULL,
    meter_id TEXT NOT NULL,
    incident_timestamp TEXT NOT NULL,
    ai_label TEXT NOT NULL,
    ai_confidence REAL,
    decision TEXT NOT NULL,
    corrected_label TEXT,
    corrected_other TEXT,
    reason_code TEXT,
    comment TEXT,
    fix_mode TEXT,
    fix_text TEXT,
    work_order_number TEXT
);
CREATE INDEX IF NOT EXISTS idx_decision_events_time ON decision_events (occurred_at);
CREATE TRIGGER IF NOT EXISTS decision_events_no_update BEFORE UPDATE ON decision_events
BEGIN SELECT RAISE(ABORT, 'the decision log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS decision_events_no_delete BEFORE DELETE ON decision_events
BEGIN SELECT RAISE(ABORT, 'the decision log is append-only'); END;
"""

#: Actions written to the decision log.
LOG_ACTIONS = ("DECISION", "FIX_SUBMITTED")
LOG_LIMIT = 1000
LOG_COLUMNS = ("event_id", "occurred_at", "operator_name", "username", "action", "episode_id", "meter_id",
               "incident_timestamp", "ai_label", "ai_confidence", "decision", "corrected_label", "corrected_other",
               "reason_code", "comment", "fix_mode", "fix_text", "work_order_number")


#: Account that automatic decisions are recorded under (no password can match it).
SYSTEM_USERNAME = "ai-auto"
AUTO_COMMENT = "Issued automatically: AI confidence 100 %."


class CaseError(ValueError):
    """A decision the case cannot accept (HTTP 400)."""


class CaseConflict(CaseError):
    """The step was already taken or is not open yet (HTTP 409)."""


@dataclass(frozen=True)
class User:
    user_id: int
    username: str
    full_name: Optional[str] = None
    role: str = "engineer"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def operator_name(self) -> str:
        """The name the decision log shows: the full name, else the username."""
        return self.full_name or self.username


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat()


def hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return digest.hex(), salt


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def normalize_fix(text: str) -> str:
    """Whitespace-insensitive form used to tell a kept AI fix from an edited one."""
    return re.sub(r"\s+", " ", text or "").strip()


class GovernanceStore:
    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._conn() as conn:
            # Older databases: bring users up to date before the schema script runs.
            user_cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)")}
            if user_cols:
                # The old display_name is replaced by full_name, which the decision log uses.
                if "display_name" in user_cols:
                    conn.execute("ALTER TABLE users DROP COLUMN display_name")
                if "is_system" not in user_cols:
                    conn.execute("ALTER TABLE users ADD COLUMN is_system INTEGER NOT NULL DEFAULT 0")
                if "full_name" not in user_cols:
                    conn.execute("ALTER TABLE users ADD COLUMN full_name TEXT")
                if "role" not in user_cols:
                    conn.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'engineer' "
                                 "CHECK (role IN ('admin', 'engineer'))")
                if "created_by" not in user_cols:
                    conn.execute("ALTER TABLE users ADD COLUMN created_by INTEGER REFERENCES users (user_id)")
            conn.executescript(SCHEMA)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    # ── accounts and sessions ────────────────────────────────────────────────
    def user_count(self) -> int:
        with self._conn() as conn:
            return conn.execute("SELECT COUNT(*) FROM users WHERE is_system = 0").fetchone()[0]

    def admin_count(self) -> int:
        with self._conn() as conn:
            return conn.execute("SELECT COUNT(*) FROM users WHERE is_system = 0 AND role = 'admin'").fetchone()[0]

    def create_user(self, username: str, password: str, full_name: Optional[str] = None, *,
                    role: str = "engineer", created_by: Optional[User] = None) -> User:
        """Creates a sign-in account. ``created_by`` is the admin who made it (None: command line or seed)."""
        username = (username or "").strip()
        full_name = (full_name or "").strip()[:200] or None
        if not USERNAME_RE.match(username):
            raise ValueError("The username needs 3 to 40 characters: letters, digits, '.', '_' or '-'.")
        if len(password or "") < MIN_PASSWORD:
            raise ValueError(f"The password needs at least {MIN_PASSWORD} characters.")
        if role not in ROLES:
            raise ValueError(f"The role must be one of {ROLES}.")
        digest, salt = hash_password(password)
        with self._conn() as conn:
            try:
                cur = conn.execute(
                    "INSERT INTO users (username, full_name, role, created_by, password_hash, salt, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (username, full_name, role, created_by.user_id if created_by else None, digest, salt,
                     _iso(_now())))
            except sqlite3.IntegrityError as exc:
                raise ValueError(f"The username {username!r} is already taken.") from exc
            return User(cur.lastrowid, username, full_name, role)

    def list_users(self) -> List[Dict[str, Any]]:
        """Every sign-in account (not the system account), oldest first, with who created it."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT u.user_id, u.username, u.full_name, u.role, u.created_at, "
                "COALESCE(c.full_name, c.username) AS created_by FROM users u "
                "LEFT JOIN users c ON c.user_id = u.created_by WHERE u.is_system = 0 ORDER BY u.user_id")
            return [dict(r) for r in rows]

    def set_full_name(self, username: str, full_name: str, *, only_if_empty: bool = False) -> bool:
        """Sets an account's full name; returns True if a row changed."""
        full_name = (full_name or "").strip()[:200]
        if not full_name:
            raise ValueError("the full name cannot be empty")
        sql = "UPDATE users SET full_name = ? WHERE username = ? AND is_system = 0"
        if only_if_empty:
            sql += " AND (full_name IS NULL OR full_name = '')"
        with self._conn() as conn:
            return conn.execute(sql, (full_name, username.strip())).rowcount > 0

    def authenticate(self, username: str, password: str) -> Optional[User]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ? AND is_system = 0",
                               ((username or "").strip(),)).fetchone()
        if row is None:
            hash_password(password or "")  # same cost whether or not the user exists
            return None
        digest, _ = hash_password(password or "", row["salt"])
        if not hmac.compare_digest(digest, row["password_hash"]):
            return None
        return User(row["user_id"], row["username"], row["full_name"], row["role"])

    def create_session(self, user: User) -> str:
        token = secrets.token_urlsafe(32)
        now = _now()
        with self._conn() as conn:
            conn.execute("DELETE FROM sessions WHERE expires_at < ?", (_iso(now),))
            conn.execute("INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                         (_token_hash(token), user.user_id, _iso(now), _iso(now + timedelta(hours=SESSION_HOURS))))
        return token

    def session_user(self, token: Optional[str]) -> Optional[User]:
        if not token:
            return None
        with self._conn() as conn:
            row = conn.execute(
                "SELECT u.user_id, u.username, u.full_name, u.role FROM sessions s JOIN users u USING (user_id) "
                "WHERE s.token_hash = ? AND s.expires_at > ?", (_token_hash(token), _iso(_now()))).fetchone()
        return User(row["user_id"], row["username"], row["full_name"], row["role"]) if row else None

    def end_session(self, token: Optional[str]) -> None:
        if token:
            with self._conn() as conn:
                conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))

    # ── incidents and decisions ──────────────────────────────────────────────
    def mark_report_opened(self, *, episode_id: str, meter_id: str, incident_timestamp: str, ai_label: str,
                           ai_confidence: Optional[float], ai_urgency: Optional[str], alert_id: Optional[str],
                           user: User) -> Dict[str, Any]:
        """Creates the incident on first sight and records the first time an engineer opened its report."""
        now = _iso(_now())
        with self._lock, self._conn() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO incidents (episode_id, alert_id, meter_id, incident_timestamp, ai_label, "
                "ai_confidence, ai_urgency, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (episode_id, alert_id, meter_id, incident_timestamp, ai_label, ai_confidence, ai_urgency, now))
            conn.execute("UPDATE incidents SET alert_id = COALESCE(alert_id, ?) WHERE episode_id = ?",
                         (alert_id, episode_id))
            conn.execute(
                "UPDATE incidents SET report_opened_at = ?, report_opened_by = ?, "
                "status = CASE WHEN status = 'NEW' THEN 'REPORT_OPENED' ELSE status END "
                "WHERE episode_id = ? AND report_opened_at IS NULL", (now, user.user_id, episode_id))
        return self.case(episode_id)

    def case(self, episode_id: str) -> Optional[Dict[str, Any]]:
        """The incident with its decision and work order, or None if no engineer has opened its report."""
        with self._conn() as conn:
            inc = conn.execute(
                "SELECT i.*, u.username AS report_opened_by_name FROM incidents i "
                "LEFT JOIN users u ON u.user_id = i.report_opened_by WHERE episode_id = ?", (episode_id,)).fetchone()
            if inc is None:
                return None
            dec = conn.execute(
                "SELECT d.*, u.username AS engineer_name, f.username AS fix_engineer_name "
                "FROM engineer_decisions d JOIN users u ON u.user_id = d.user_id "
                "LEFT JOIN users f ON f.user_id = d.fix_user_id WHERE d.incident_id = ?",
                (inc["incident_id"],)).fetchone()
            wo = conn.execute("SELECT work_order_id, number, version, created_at FROM work_orders WHERE incident_id = ?",
                              (inc["incident_id"],)).fetchone()
        out = dict(inc)
        out["decision"] = dict(dec) if dec else None
        out["work_order"] = dict(wo) if wo else None
        return out

    def reset_cases(self) -> int:
        """Forgets every case (incidents, decisions, work orders); accounts, sessions and the decision log are kept.

        Work-order numbers start again at 00001. Returns how many cases were removed.
        """
        with self._lock, self._conn() as conn:
            removed = conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
            for table in ("work_orders", "engineer_decisions", "incidents"):
                conn.execute(f"DELETE FROM {table}")
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'sqlite_sequence'").fetchone():
                conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('work_orders', 'engineer_decisions', 'incidents')")
        return removed

    def statuses(self) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute("SELECT episode_id, alert_id, meter_id, incident_timestamp, status FROM incidents")
            return [dict(r) for r in rows]

    def decide(self, episode_id: str, user: User, decision: str, *, ai_fix_text: Optional[str],
               corrected_label: Optional[str] = None, corrected_other: Optional[str] = None,
               reason_code: Optional[str] = None, comment: Optional[str] = None) -> Dict[str, Any]:
        """Records Decision 1 (final). ``ai_fix_text`` is the AI/engine fix for the label the case now carries."""
        decision = (decision or "").upper()
        comment = (comment or "").strip()[:MAX_TEXT] or None
        corrected_label = (corrected_label or "").strip() or None
        corrected_other = (corrected_other or "").strip()[:200] or None
        reason_code = (reason_code or "").strip() or None
        if decision not in DECISIONS:
            raise CaseError(f"decision must be one of {DECISIONS}")
        with self._lock, self._conn() as conn:
            inc = conn.execute("SELECT * FROM incidents WHERE episode_id = ?", (episode_id,)).fetchone()
            if inc is None or inc["report_opened_at"] is None:
                raise CaseConflict("Open the engineer report before deciding.")
            if conn.execute("SELECT 1 FROM engineer_decisions WHERE incident_id = ?", (inc["incident_id"],)).fetchone():
                raise CaseConflict("A decision was already recorded for this case and cannot be changed.")
            if decision == "RECTIFY":
                if corrected_label not in (*RECTIFY_LABELS, OTHER_LABEL):
                    raise CaseError("Choose the correct diagnosis.")
                if corrected_label == inc["ai_label"]:
                    raise CaseError("The corrected diagnosis must differ from the AI diagnosis; use Confirm instead.")
                if corrected_label == OTHER_LABEL and not corrected_other:
                    raise CaseError("Describe the correct diagnosis.")
                if not comment:
                    raise CaseError("A comment is required to rectify the diagnosis.")
            else:
                corrected_label = corrected_other = None
            if decision == "DISMISS":
                if not comment:
                    raise CaseError("A comment is required to dismiss the case.")
                if reason_code is not None and reason_code not in DISMISS_REASONS:
                    raise CaseError(f"reason_code must be one of {DISMISS_REASONS}")
                ai_fix_text = None
            else:
                reason_code = None
                if corrected_label != OTHER_LABEL:
                    corrected_other = None
            now = _iso(_now())
            conn.execute(
                "INSERT INTO engineer_decisions (incident_id, user_id, ai_label, decision, corrected_label, "
                "corrected_other, reason_code, comment, decided_at, ai_fix_text) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (inc["incident_id"], user.user_id, inc["ai_label"], decision, corrected_label, corrected_other,
                 reason_code, comment, now, ai_fix_text or ""))
            # Same transaction: a decision is never recorded without its log row, nor the reverse.
            self._log(conn, user, "DECISION", inc, now, decision=decision, corrected_label=corrected_label,
                      corrected_other=corrected_other, reason_code=reason_code, comment=comment)
            status = {"CONFIRM": "CONFIRMED", "RECTIFY": "RECTIFIED", "DISMISS": "DISMISSED"}[decision]
            conn.execute("UPDATE incidents SET status = ? WHERE incident_id = ?", (status, inc["incident_id"]))
        return self.case(episode_id)

    def submit_fix(self, episode_id: str, user: User, final_fix_text: str, content: Dict[str, Any],
                   ai_fix_variants: Iterable[str] = ()) -> Dict[str, Any]:
        """Records Decision 2 (final) and issues work order v1 with ``content`` as its frozen snapshot.

        ``ai_fix_variants`` are the AI fix in every console language: submitting any of them unchanged is
        recorded as 'kept', whichever language the console was in when the decision was made.
        """
        text = (final_fix_text or "").strip()
        if not text:
            raise CaseError("Write the instruction for the technician.")
        if len(text) > MAX_TEXT:
            raise CaseError(f"The instruction is limited to {MAX_TEXT} characters.")
        now = _now()
        with self._lock, self._conn() as conn:
            inc = conn.execute("SELECT * FROM incidents WHERE episode_id = ?", (episode_id,)).fetchone()
            dec = inc and conn.execute("SELECT * FROM engineer_decisions WHERE incident_id = ?",
                                       (inc["incident_id"],)).fetchone()
            if not dec or dec["decision"] == "DISMISS":
                raise CaseConflict("Confirm or rectify the diagnosis before choosing the fix.")
            if dec["final_fix_text"] is not None:
                raise CaseConflict("The fix was already submitted and cannot be changed.")
            kept = {normalize_fix(t) for t in (dec["ai_fix_text"], *ai_fix_variants) if t}
            mode = "kept" if normalize_fix(text) in kept else "edited"
            conn.execute("UPDATE engineer_decisions SET final_fix_text = ?, fix_mode = ?, fix_user_id = ?, "
                         "fix_submitted_at = ? WHERE decision_id = ?",
                         (text, mode, user.user_id, _iso(now), dec["decision_id"]))
            snapshot = dict(content, action=text, approved_by=user.username)
            number = self._issue_work_order(conn, inc["incident_id"], dec["decision_id"], user, snapshot, now)
            self._log(conn, user, "FIX_SUBMITTED", inc, _iso(now), decision=dec["decision"],
                      corrected_label=dec["corrected_label"], corrected_other=dec["corrected_other"],
                      fix_mode=mode, fix_text=text, work_order_number=number)
        return self.case(episode_id)

    @staticmethod
    def _issue_work_order(conn: sqlite3.Connection, incident_id: int, decision_id: int, user: User,
                          snapshot: Dict[str, Any], now: datetime) -> str:
        snapshot = dict(snapshot, issued_at=_iso(now), version=1)
        cur = conn.execute(
            "INSERT INTO work_orders (incident_id, decision_id, version, content_json, created_by, created_at) "
            "VALUES (?, ?, 1, ?, ?, ?)", (incident_id, decision_id, "{}", user.user_id, _iso(now)))
        number = f"WO-{now:%Y-%m-%d}-{cur.lastrowid:05d}"
        snapshot["number"] = number
        conn.execute("UPDATE work_orders SET number = ?, content_json = ? WHERE work_order_id = ?",
                     (number, json.dumps(snapshot, ensure_ascii=False), cur.lastrowid))
        conn.execute("UPDATE incidents SET status = 'WORK_ORDER_ISSUED' WHERE incident_id = ?", (incident_id,))
        return number

    @staticmethod
    def _log(conn: sqlite3.Connection, user: User, action: str, inc: sqlite3.Row, occurred_at: str, *,
             decision: str, **details: Any) -> None:
        """Appends one row to the decision log, inside the caller's transaction."""
        row = {"occurred_at": occurred_at, "user_id": user.user_id, "username": user.username,
               "operator_name": user.operator_name, "action": action, "episode_id": inc["episode_id"],
               "meter_id": inc["meter_id"], "incident_timestamp": inc["incident_timestamp"],
               "ai_label": inc["ai_label"], "ai_confidence": inc["ai_confidence"], "decision": decision, **details}
        conn.execute(f"INSERT INTO decision_events ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                     tuple(row.values()))

    def decision_log(self, *, operator: Optional[str] = None, action: Optional[str] = None,
                     limit: int = LOG_LIMIT) -> List[Dict[str, Any]]:
        """Decision-log rows, newest first; ``operator`` matches the operator name exactly."""
        where, args = [], []
        if operator:
            where.append("operator_name = ?")
            args.append(operator)
        if action:
            if action not in LOG_ACTIONS:
                raise CaseError(f"action must be one of {LOG_ACTIONS}")
            where.append("action = ?")
            args.append(action)
        sql = f"SELECT {', '.join(LOG_COLUMNS)} FROM decision_events"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY event_id DESC LIMIT ?"
        with self._conn() as conn:
            return [dict(r) for r in conn.execute(sql, (*args, max(1, int(limit))))]

    def decision_log_operators(self) -> List[str]:
        """Every operator name that appears in the decision log, for the filter."""
        with self._conn() as conn:
            return [r[0] for r in conn.execute(
                "SELECT DISTINCT operator_name FROM decision_events ORDER BY operator_name COLLATE NOCASE")]

    def system_user(self) -> User:
        """The account automatic decisions are recorded under. It cannot sign in."""
        with self._lock, self._conn() as conn:
            row = conn.execute("SELECT user_id, username FROM users WHERE username = ?", (SYSTEM_USERNAME,)).fetchone()
            if row is None:
                cur = conn.execute(
                    "INSERT INTO users (username, is_system, password_hash, salt, created_at) VALUES (?, 1, ?, ?, ?)",
                    (SYSTEM_USERNAME, secrets.token_hex(32), secrets.token_hex(16), _iso(_now())))
                return User(cur.lastrowid, SYSTEM_USERNAME)
            return User(row["user_id"], row["username"])

    def auto_issue(self, *, episode_id: str, meter_id: str, incident_timestamp: str, ai_label: str,
                   ai_confidence: float, ai_urgency: Optional[str], alert_id: Optional[str], fix_text: str,
                   content: Dict[str, Any]) -> Dict[str, Any]:
        """Confirms a 100 %-confidence diagnosis and issues its work order with the AI fix, without an engineer.

        Recorded under the system account; does nothing if the case already has a decision.
        """
        system = self.system_user()
        now = _now()
        with self._lock, self._conn() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO incidents (episode_id, alert_id, meter_id, incident_timestamp, ai_label, "
                "ai_confidence, ai_urgency, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (episode_id, alert_id, meter_id, incident_timestamp, ai_label, ai_confidence, ai_urgency, _iso(now)))
            conn.execute("UPDATE incidents SET alert_id = COALESCE(alert_id, ?) WHERE episode_id = ?", (alert_id, episode_id))
            inc = conn.execute("SELECT * FROM incidents WHERE episode_id = ?", (episode_id,)).fetchone()
            if conn.execute("SELECT 1 FROM engineer_decisions WHERE incident_id = ?", (inc["incident_id"],)).fetchone():
                return self.case(episode_id)
            text = (fix_text or "").strip()
            cur = conn.execute(
                "INSERT INTO engineer_decisions (incident_id, user_id, ai_label, decision, comment, decided_at, "
                "ai_fix_text, final_fix_text, fix_mode, fix_user_id, fix_submitted_at) "
                "VALUES (?, ?, ?, 'CONFIRM', ?, ?, ?, ?, 'kept', ?, ?)",
                (inc["incident_id"], system.user_id, ai_label, AUTO_COMMENT, _iso(now), text, text,
                 system.user_id, _iso(now)))
            snapshot = dict(content, action=text, approved_by=system.username, automatic=True)
            self._issue_work_order(conn, inc["incident_id"], cur.lastrowid, system, snapshot, now)
        return self.case(episode_id)

    def work_order(self, episode_id: str) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            row = conn.execute("SELECT w.content_json FROM work_orders w JOIN incidents i USING (incident_id) "
                               "WHERE i.episode_id = ?", (episode_id,)).fetchone()
        return json.loads(row["content_json"]) if row else None
