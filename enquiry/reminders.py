"""Viewing reminders.

A booking gets a reminder at each offset in config (24 hours and 2 hours by
default). Each (booking, offset) pair is recorded once, so a job that runs
every 15 minutes sends one reminder, not ninety-six.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from .config import Config
from .store import Store


def due(store: Store, now: datetime, offsets: list[int]) -> list[tuple[dict, int]]:
    out: list[tuple[dict, int]] = []
    for booking in store.bookings():
        if booking["status"] != "booked":
            continue
        viewing_at = datetime.fromisoformat(booking["viewing_at"])
        if now >= viewing_at:
            continue
        for offset in offsets:
            if store.reminder_sent(booking["id"], offset):
                continue
            if now >= viewing_at - timedelta(hours=offset):
                out.append((booking, offset))
    return out


def send_due(cfg: Config, store: Store, transport, now: datetime) -> list[dict]:
    sent: list[dict] = []
    for booking, offset in due(store, now, cfg.reminder_offsets_hours):
        viewing_at = datetime.fromisoformat(booking["viewing_at"])
        label = viewing_at.strftime("%a %d %b at %H:%M")
        text = cfg.reminder_text(booking["area"] or "the unit", label, offset)
        result = transport.send(booking["wa_id"], text, kind="reminder", now=now)
        store.record_outbound(booking["wa_id"], text, now)
        store.mark_reminded(booking["id"], offset, now)
        store.log_event(booking["wa_id"], "reminder_sent", f"{booking['id']} at -{offset}h", now)
        sent.append(
            {
                "booking_id": booking["id"],
                "wa_id": booking["wa_id"],
                "offset_hours": offset,
                "sent_at": now.isoformat(),
                "body": text,
                "delivered": result.delivered,
            }
        )
    return sent
