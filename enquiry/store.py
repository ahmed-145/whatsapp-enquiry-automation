"""SQLite store: conversations, leads, messages, bookings, reminders, events.

One file, no server, and a schema a client can read. docs/sheets-swap.md
describes how to mirror the lead rows to a Google Sheet through LeadSink.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    wa_id            TEXT PRIMARY KEY,
    profile_name     TEXT,
    state            TEXT NOT NULL DEFAULT 'new',
    opted_out        INTEGER NOT NULL DEFAULT 0,
    clarifying_asked INTEGER NOT NULL DEFAULT 0,
    offer_json       TEXT,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS leads (
    wa_id       TEXT PRIMARY KEY,
    name        TEXT,
    area        TEXT,
    budget_aed  INTEGER,
    timing      TEXT,
    deal_type   TEXT,
    score       INTEGER NOT NULL DEFAULT 0,
    status      TEXT NOT NULL DEFAULT 'new',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    wa_message_id TEXT PRIMARY KEY,
    wa_id         TEXT NOT NULL,
    direction     TEXT NOT NULL,
    body          TEXT NOT NULL,
    ts            TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS faq_hits (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    wa_id  TEXT NOT NULL,
    faq_id TEXT NOT NULL,
    ts     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS unanswered (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    wa_id TEXT NOT NULL,
    body  TEXT NOT NULL,
    ts    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
    id         TEXT PRIMARY KEY,
    wa_id      TEXT NOT NULL,
    area       TEXT,
    viewing_at TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'booked',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reminders_sent (
    booking_id   TEXT NOT NULL,
    offset_hours INTEGER NOT NULL,
    sent_at      TEXT NOT NULL,
    PRIMARY KEY (booking_id, offset_hours)
);
CREATE TABLE IF NOT EXISTS events (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    wa_id  TEXT,
    kind   TEXT NOT NULL,
    detail TEXT,
    ts     TEXT NOT NULL
);
"""


def _iso(dt: datetime) -> str:
    return dt.isoformat()


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # -- messages ---------------------------------------------------------
    def record_inbound(self, msg) -> bool:
        """False when this wa_message_id was already handled (Meta retries)."""
        try:
            self.conn.execute(
                "INSERT INTO messages (wa_message_id, wa_id, direction, body, ts) VALUES (?,?,?,?,?)",
                (msg.message_id, msg.wa_id, "in", msg.text, _iso(msg.timestamp)),
            )
        except sqlite3.IntegrityError:
            return False
        self.conn.commit()
        return True

    def record_outbound(self, to: str, body: str, ts: datetime) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO messages (wa_message_id, wa_id, direction, body, ts) VALUES (?,?,?,?,?)",
            (f"out-{to}-{_iso(ts)}-{abs(hash(body)) % 10**8}", to, "out", body, _iso(ts)),
        )
        self.conn.commit()

    # -- conversations ----------------------------------------------------
    def conversation(self, wa_id: str, profile_name: str, now: datetime) -> dict:
        row = self.conn.execute(
            "SELECT * FROM conversations WHERE wa_id = ?", (wa_id,)
        ).fetchone()
        if row is None:
            self.conn.execute(
                "INSERT INTO conversations (wa_id, profile_name, state, created_at, updated_at) VALUES (?,?,?,?,?)",
                (wa_id, profile_name, "new", _iso(now), _iso(now)),
            )
            self.conn.commit()
            row = self.conn.execute(
                "SELECT * FROM conversations WHERE wa_id = ?", (wa_id,)
            ).fetchone()
        return dict(row)

    def set_state(self, wa_id: str, state: str, now: datetime, clarifying: int | None = None) -> None:
        if clarifying is None:
            self.conn.execute(
                "UPDATE conversations SET state = ?, updated_at = ? WHERE wa_id = ?",
                (state, _iso(now), wa_id),
            )
        else:
            self.conn.execute(
                "UPDATE conversations SET state = ?, clarifying_asked = ?, updated_at = ? WHERE wa_id = ?",
                (state, clarifying, _iso(now), wa_id),
            )
        self.conn.commit()

    def set_offer(self, wa_id: str, offer_json: str, now: datetime) -> None:
        self.conn.execute(
            "UPDATE conversations SET offer_json = ?, updated_at = ? WHERE wa_id = ?",
            (offer_json, _iso(now), wa_id),
        )
        self.conn.commit()

    def offer(self, wa_id: str) -> list[dict]:
        row = self.conn.execute(
            "SELECT offer_json FROM conversations WHERE wa_id = ?", (wa_id,)
        ).fetchone()
        if not row or not row["offer_json"]:
            return []
        return json.loads(row["offer_json"])

    def opt_out(self, wa_id: str, now: datetime) -> None:
        self.conn.execute(
            "UPDATE conversations SET opted_out = 1, state = 'stopped', updated_at = ? WHERE wa_id = ?",
            (_iso(now), wa_id),
        )
        self.conn.commit()

    # -- leads ------------------------------------------------------------
    def lead(self, wa_id: str, now: datetime) -> dict:
        row = self.conn.execute("SELECT * FROM leads WHERE wa_id = ?", (wa_id,)).fetchone()
        if row is None:
            self.conn.execute(
                "INSERT INTO leads (wa_id, status, created_at, updated_at) VALUES (?,?,?,?)",
                (wa_id, "new", _iso(now), _iso(now)),
            )
            self.conn.commit()
            row = self.conn.execute("SELECT * FROM leads WHERE wa_id = ?", (wa_id,)).fetchone()
        return dict(row)

    def save_lead(self, lead: dict, now: datetime) -> None:
        self.conn.execute(
            """UPDATE leads SET name=?, area=?, budget_aed=?, timing=?, deal_type=?,
                               score=?, status=?, updated_at=? WHERE wa_id=?""",
            (
                lead.get("name"), lead.get("area"), lead.get("budget_aed"),
                lead.get("timing"), lead.get("deal_type"), lead.get("score", 0),
                lead.get("status", "new"), _iso(now), lead["wa_id"],
            ),
        )
        self.conn.commit()

    # -- logs -------------------------------------------------------------
    def log_faq(self, wa_id: str, faq_id: str, ts: datetime) -> None:
        self.conn.execute(
            "INSERT INTO faq_hits (wa_id, faq_id, ts) VALUES (?,?,?)", (wa_id, faq_id, _iso(ts))
        )
        self.conn.commit()

    def log_unanswered(self, wa_id: str, body: str, ts: datetime) -> None:
        self.conn.execute(
            "INSERT INTO unanswered (wa_id, body, ts) VALUES (?,?,?)", (wa_id, body, _iso(ts))
        )
        self.conn.commit()

    def log_event(self, wa_id: str | None, kind: str, detail: str, ts: datetime) -> None:
        self.conn.execute(
            "INSERT INTO events (wa_id, kind, detail, ts) VALUES (?,?,?,?)",
            (wa_id, kind, detail, _iso(ts)),
        )
        self.conn.commit()

    # -- bookings ---------------------------------------------------------
    def create_booking(self, wa_id: str, area: str, viewing_at: datetime, now: datetime) -> str:
        booking_id = f"bk-{wa_id[-4:]}-{viewing_at:%Y%m%d%H%M}"
        self.conn.execute(
            "INSERT OR REPLACE INTO bookings (id, wa_id, area, viewing_at, status, created_at) VALUES (?,?,?,?,?,?)",
            (booking_id, wa_id, area, _iso(viewing_at), "booked", _iso(now)),
        )
        self.conn.commit()
        return booking_id

    def bookings(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM bookings ORDER BY viewing_at").fetchall()
        return [dict(r) for r in rows]

    def reminder_sent(self, booking_id: str, offset_hours: int) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM reminders_sent WHERE booking_id = ? AND offset_hours = ?",
            (booking_id, offset_hours),
        ).fetchone()
        return row is not None

    def mark_reminded(self, booking_id: str, offset_hours: int, ts: datetime) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO reminders_sent (booking_id, offset_hours, sent_at) VALUES (?,?,?)",
            (booking_id, offset_hours, _iso(ts)),
        )
        self.conn.commit()

    def mark_booking_status(self, booking_id: str, status: str) -> None:
        self.conn.execute("UPDATE bookings SET status = ? WHERE id = ?", (status, booking_id))
        self.conn.commit()
