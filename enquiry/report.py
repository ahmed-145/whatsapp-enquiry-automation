"""The weekly report: counts, not adjectives.

Everything here is a query over what the system recorded. If a number is not
in the database, it is not in the report.
"""
from __future__ import annotations

from datetime import datetime

from .store import Store


def weekly(store: Store, since: datetime, until: datetime, handoff_phone: str = "") -> dict:
    lo, hi = since.isoformat(), until.isoformat()
    q = store.conn.execute

    enquiries = q(
        "SELECT count(DISTINCT wa_id) FROM messages WHERE direction='in' AND ts >= ? AND ts < ?",
        (lo, hi),
    ).fetchone()[0]
    messages_in = q(
        "SELECT count(*) FROM messages WHERE direction='in' AND ts >= ? AND ts < ?", (lo, hi)
    ).fetchone()[0]
    replied = q(
        "SELECT count(DISTINCT wa_id) FROM messages WHERE direction='out' AND wa_id != ? AND ts >= ? AND ts < ?",
        (handoff_phone, lo, hi),
    ).fetchone()[0]
    messages_out = q(
        "SELECT count(*) FROM messages WHERE direction='out' AND wa_id != ? AND ts >= ? AND ts < ?",
        (handoff_phone, lo, hi),
    ).fetchone()[0]

    leads = [dict(r) for r in q("SELECT * FROM leads").fetchall()]
    captured = [l for l in leads if l["area"] or l["budget_aed"] or l["timing"]]
    qualified = [l for l in leads if (l["score"] or 0) >= 50]
    booked = [l for l in leads if l["status"] == "booked"]
    escalated = [l for l in leads if l["status"] == "escalated"]
    opted_out = [l for l in leads if l["status"] == "opted_out"]

    bookings = [dict(r) for r in q("SELECT * FROM bookings WHERE created_at >= ? AND created_at < ?", (lo, hi)).fetchall()]
    reminders = q(
        "SELECT count(*) FROM reminders_sent WHERE sent_at >= ? AND sent_at < ?", (lo, hi)
    ).fetchone()[0]
    faq_rows = q(
        "SELECT faq_id, count(*) AS n FROM faq_hits WHERE ts >= ? AND ts < ? GROUP BY faq_id ORDER BY n DESC, faq_id",
        (lo, hi),
    ).fetchall()
    unanswered = [dict(r) for r in q(
        "SELECT body, wa_id, ts FROM unanswered WHERE ts >= ? AND ts < ? ORDER BY ts", (lo, hi)
    ).fetchall()]
    duplicates = q(
        "SELECT count(*) FROM events WHERE kind='duplicate_dropped' AND ts >= ? AND ts < ?", (lo, hi)
    ).fetchone()[0]
    spam = q(
        "SELECT count(*) FROM events WHERE kind='spam_filtered' AND ts >= ? AND ts < ?", (lo, hi)
    ).fetchone()[0]

    return {
        "window": {"since": lo, "until": hi},
        "enquiries": enquiries,
        "messages_in": messages_in,
        "messages_out": messages_out,
        "enquiries_with_a_reply": replied,
        "leads_captured": len(captured),
        "leads_qualified": len(qualified),
        "bookings": len(bookings),
        "reminders_sent": reminders,
        "escalated_to_a_person": len(escalated),
        "opted_out": len(opted_out),
        "handled_without_a_person": max(enquiries - len(escalated), 0),
        "duplicate_deliveries_dropped": duplicates,
        "spam_filtered": spam,
        "unanswered_questions": len(unanswered),
        "unanswered_samples": [u["body"][:120] for u in unanswered[:3]],
        "faq_hits": {r["faq_id"]: r["n"] for r in faq_rows},
    }


def render_markdown(data: dict) -> str:
    window = data["window"]
    faq_lines = "\n".join(
        f"| {faq_id} | {count} |" for faq_id, count in data["faq_hits"].items()
    ) or "| - | 0 |"
    unanswered = data["unanswered_samples"]
    unanswered_block = (
        "\n".join(f"- \"{text}\"" for text in unanswered) if unanswered else "- none"
    )
    return f"""# Weekly report

Window: {window['since']} to {window['until']}

| Metric | Value |
| --- | --- |
| Enquiries (people who wrote in) | {data['enquiries']} |
| Messages received | {data['messages_in']} |
| Messages sent by the system | {data['messages_out']} |
| Enquiries that got a reply | {data['enquiries_with_a_reply']} |
| Leads captured (at least one field) | {data['leads_captured']} |
| Leads qualified (area + budget + timing) | {data['leads_qualified']} |
| Viewings booked | {data['bookings']} |
| Reminders sent | {data['reminders_sent']} |
| Handed to a person | {data['escalated_to_a_person']} |
| Opted out | {data['opted_out']} |
| Handled with no person involved | {data['handled_without_a_person']} |
| Duplicate deliveries dropped | {data['duplicate_deliveries_dropped']} |
| Spam messages filtered (no reply) | {data['spam_filtered']} |
| Questions the system could not answer | {data['unanswered_questions']} |

## Answers served from config

| Question | Times |
| --- | --- |
{faq_lines}

## What fell through

Questions with no configured answer, oldest first (these are the ones to add
to config/agency.json):

{unanswered_block}
"""
