"""The conversation state machine.

One inbound message in, zero or more outbound messages out. Every step is
recorded in SQLite, so the weekly report is a query rather than a guess.

States: new -> menu -> booking -> booked, plus human (escalated) and stopped
(opted out). An FAQ can be answered in any state without leaving it.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import faq as faq_mod
from . import nlu
from .config import Config
from .store import Store
from .transport import InboundMessage

DUBAI = ZoneInfo("Asia/Dubai")
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def is_open(when: datetime, cfg: Config) -> bool:
    hours = cfg.business["hours"]
    weekday = WEEKDAYS[when.weekday()]
    clock = when.strftime("%H:%M")
    if weekday == "Fri":
        open_at, close_at = hours["friday"].split("-")
        return open_at <= clock < close_at
    if weekday in hours["weekdays"]:
        return hours["open"] <= clock < hours["close"]
    return False


def inventory_for(cfg: Config, area: str, deal_type: str | None) -> dict | None:
    for row in cfg.data.get("inventory", []):
        if row["area"] == area and row["deal_type"] == (deal_type or "buy"):
            return row
    return None


def money(amount: int) -> str:
    if amount >= 1_000_000:
        text = f"{amount / 1_000_000:.2f}".rstrip("0").rstrip(".")
        return f"AED {text}m"
    return f"AED {amount:,}"


def budget_fits(cfg: Config, lead: dict) -> bool | None:
    """True/False against the configured inventory, None when we cannot tell."""
    if not lead.get("area") or not lead.get("budget_aed"):
        return None
    row = inventory_for(cfg, lead["area"], lead.get("deal_type"))
    if row is None:
        return None
    return lead["budget_aed"] >= row["from_aed"]


class Engine:
    def __init__(self, cfg: Config, store: Store, transport, sink=None):
        self.cfg = cfg
        self.store = store
        self.transport = transport
        self.sink = sink

    # -- sending ----------------------------------------------------------
    def _say(self, msg: InboundMessage, text: str, kind: str = "text") -> dict:
        now = msg.timestamp.astimezone(DUBAI)
        result = self.transport.send(msg.wa_id, text, kind=kind, now=now)
        self.store.record_outbound(msg.wa_id, text, now)
        return {
            "to": msg.wa_id,
            "kind": kind,
            "body": text,
            "delivered": result.delivered,
            "message_id": result.message_id,
        }

    def _escalate(self, msg: InboundMessage, lead: dict, reason: str) -> list[dict]:
        now = msg.timestamp.astimezone(DUBAI)
        self.store.set_state(msg.wa_id, "human", now)
        lead["status"] = "escalated"
        lead["score"] = nlu.score_lead(lead, self.cfg)
        self.store.save_lead(lead, now)
        self.store.log_event(msg.wa_id, "escalated", reason, now)
        summary = (
            f"Escalation: {lead.get('name') or msg.wa_id} ({msg.wa_id}). "
            f"area={lead.get('area') or '-'} budget={lead.get('budget_aed') or '-'} "
            f"timing={lead.get('timing') or '-'} deal={lead.get('deal_type') or '-'} "
            f"score={lead.get('score')}. Reason: {reason}. Last message: {msg.text[:160]}"
        )
        handoff = self.transport.send(self.cfg.handoff_phone, summary, kind="agent_note", now=now)
        self.store.record_outbound(self.cfg.handoff_phone, summary, now)
        return [
            self._say(msg, self.cfg.escalation_text()),
            {
                "to": self.cfg.handoff_phone,
                "kind": "agent_note",
                "body": summary,
                "delivered": handoff.delivered,
                "message_id": handoff.message_id,
            },
        ]

    # -- slots ------------------------------------------------------------
    def _slots(self, msg: InboundMessage) -> list[dict]:
        now = msg.timestamp.astimezone(DUBAI)
        wanted = int(self.cfg.viewing_slots["max_offers"])
        offers: list[dict] = []
        day = now
        for _ in range(7):
            day = day + timedelta(days=1)
            for clock in self.cfg.viewing_slots["times"]:
                candidate = datetime.fromisoformat(f"{day.date()}T{clock}:00").replace(tzinfo=DUBAI)
                if candidate <= now or not is_open(candidate, self.cfg):
                    continue
                offers.append({"at": candidate.isoformat(), "label": candidate.strftime("%a %d %b, %H:%M")})
                break
            if len(offers) >= wanted:
                break
        return offers[:wanted]

    def _offer_slots(self, msg: InboundMessage, lead: dict) -> list[dict]:
        now = msg.timestamp.astimezone(DUBAI)
        offers = self._slots(msg)
        self.store.set_offer(msg.wa_id, json.dumps(offers), now)
        self.store.set_state(msg.wa_id, "booking", now)
        lead["status"] = "booking_offered"
        lead["score"] = nlu.score_lead(lead, self.cfg)
        self.store.save_lead(lead, now)
        lines = "\n".join(f"{i + 1}. {o['label']}" for i, o in enumerate(offers))
        text = (
            f"Thanks. We have units in {lead.get('area')} in that range. Two viewing slots are open:\n"
            f"{lines}\nReply 1 or 2 to take one, or tell me a time that suits you better."
        )
        return [self._say(msg, text)]

    @staticmethod
    def _pick_slot(text: str, offers: list[dict]) -> dict | None:
        if not offers:
            return None
        t = nlu.normalize(text)
        if t in ("1", "one", "first", "الاول"):
            return offers[0]
        if len(offers) > 1 and t in ("2", "two", "second", "التاني"):
            return offers[1]
        for offer in offers:
            when = datetime.fromisoformat(offer["at"])
            hour = when.hour
            candidates = {
                when.strftime("%H:%M"),
                f"{hour}",
                f"{hour}:00",
                f"{hour}am" if hour < 12 else f"{hour - 12 or 12}pm",
            }
            if any(c and c in t for c in candidates):
                return offer
        return None

    # -- main -------------------------------------------------------------
    def handle(self, msg: InboundMessage) -> list[dict]:
        now = msg.timestamp.astimezone(DUBAI)
        if not self.store.record_inbound(msg):
            self.store.log_event(msg.wa_id, "duplicate_dropped", msg.message_id, now)
            return []

        conv = self.store.conversation(msg.wa_id, msg.profile_name, now)
        if conv["opted_out"]:
            self.store.log_event(msg.wa_id, "ignored_after_opt_out", msg.text[:120], now)
            return []

        lead = self.store.lead(msg.wa_id, now)
        lead["name"] = lead.get("name") or msg.profile_name or None

        text = msg.text or ""
        intent = nlu.detect_intent(text)
        for field, value in (
            ("area", nlu.extract_area(text, self.cfg)),
            ("budget_aed", nlu.extract_budget(text)),
            ("timing", nlu.extract_timing(text)),
            ("deal_type", nlu.extract_deal_type(text)),
        ):
            if value:
                lead[field] = value

        faq_id, faq_answer = faq_mod.answer(text, self.cfg)
        if faq_id:
            self.store.log_faq(msg.wa_id, faq_id, now)

        out: list[dict] = []

        # 0. obvious cold spam gets no reply at all: answering confirms the number
        if nlu.looks_like_spam(text):
            lead["status"] = "spam"
            self.store.save_lead(lead, now)
            self.store.log_event(msg.wa_id, "spam_filtered", text[:120], now)
            return []

        # 1. opt-out wins over everything
        if intent == nlu.OPT_OUT:
            self.store.opt_out(msg.wa_id, now)
            lead["status"] = "opted_out"
            self.store.save_lead(lead, now)
            self.store.log_event(msg.wa_id, "opt_out", text[:120], now)
            return [self._say(msg, "Understood. I have taken you off the list and you will not hear from me again. If you ever need us, message this number.")]

        # 2. answer a question first, if they asked one
        if faq_answer:
            out.append(self._say(msg, faq_answer))

        # 3. a slot choice while a viewing is being booked
        if conv["state"] == "booking":
            picked = self._pick_slot(text, self.store.offer(msg.wa_id))
            if picked is not None:
                when = datetime.fromisoformat(picked["at"])
                for previous in self.store.bookings():
                    if previous["wa_id"] == msg.wa_id and previous["status"] == "booked":
                        self.store.mark_booking_status(previous["id"], "moved")
                booking_id = self.store.create_booking(msg.wa_id, lead.get("area") or "", when, now)
                lead["status"] = "booked"
                lead["score"] = nlu.score_lead(lead, self.cfg)
                self.store.save_lead(lead, now)
                self.store.set_state(msg.wa_id, "booked", now)
                self.store.log_event(msg.wa_id, "booking_created", booking_id, now)
                out.append(
                    self._say(
                        msg,
                        f"Booked: {lead.get('area') or 'the unit'} on {picked['label']}. "
                        "I will send a reminder before it. Reply 2 to move it, or ask me anything in the meantime.",
                    )
                )
                return out

        # 4. a confirmed or moved booking
        if conv["state"] == "booked":
            t = nlu.normalize(text)
            if t in ("1", "yes", "confirm", "ok"):
                self.store.log_event(msg.wa_id, "booking_confirmed", "", now)
                out.append(self._say(msg, "Confirmed, see you then."))
                return out
            if t in ("2", "move", "change"):
                out.extend(self._offer_slots(msg, lead))
                return out

        # 5. explicit requests
        if intent == nlu.HUMAN:
            return out + self._escalate(msg, lead, "asked for a person")

        if intent == nlu.BOOK_VIEWING:
            missing = nlu.next_question(lead)
            if missing:
                self.store.set_state(msg.wa_id, "menu", now)
                out.append(self._say(msg, self.cfg.missing_field_question(missing)))
                lead["score"] = nlu.score_lead(lead, self.cfg)
                self.store.save_lead(lead, now)
                return out
            return out + self._offer_slots(msg, lead)

        # 6. a menu number
        if conv["state"] == "menu" and not out:
            choice = nlu.normalize(text)
            if choice in ("1", "2", "3"):
                if choice == "1":
                    out.append(self._say(msg, f"Which area? We cover {self.cfg.areas_text()}."))
                elif choice == "2":
                    questions = ", ".join(f["question"] for f in self.cfg.faqs[:4])
                    out.append(self._say(msg, f"Ask me any of these, or your own question: {questions}."))
                else:
                    missing = nlu.next_question(lead)
                    if missing:
                        out.append(self._say(msg, self.cfg.missing_field_question(missing)))
                    else:
                        out.extend(self._offer_slots(msg, lead))
                lead["score"] = nlu.score_lead(lead, self.cfg)
                self.store.save_lead(lead, now)
                return out

        # 7. area and budget known: offer viewings, unless the budget is short
        if not out and lead.get("area") and lead.get("budget_aed") and budget_fits(self.cfg, lead) is not False:
            return out + self._offer_slots(msg, lead)

        # 8. a budget that does not reach the area: say so, once
        if not out and budget_fits(self.cfg, lead) is False:
            row = inventory_for(self.cfg, lead["area"], lead.get("deal_type"))
            already = self.store.conn.execute(
                "SELECT 1 FROM events WHERE wa_id = ? AND kind = 'out_of_range'", (msg.wa_id,)
            ).fetchone()
            if row and not already:
                self.store.log_event(msg.wa_id, "out_of_range", f"{lead['area']} from {row['from_aed']}", now)
                out.append(
                    self._say(
                        msg,
                        f"Honest answer: the lowest we have in {lead['area']} right now is about "
                        f"{money(row['from_aed'])}. If you can stretch to that I will send the options; "
                        f"if not, tell me and I will show you the closest area that fits your budget.",
                    )
                )
                lead["score"] = nlu.score_lead(lead, self.cfg)
                self.store.save_lead(lead, now)
                return out

        # 9. first contact: the menu
        if conv["state"] == "new":
            self.store.set_state(msg.wa_id, "menu", now)
            out.append(self._say(msg, self.cfg.menu_text(lead.get("name") or "")))
            lead["score"] = nlu.score_lead(lead, self.cfg)
            self.store.save_lead(lead, now)
            return out

        # 10. nothing matched: one clarifying question, then a person
        if not out:
            gave_a_field = bool(
                nlu.extract_area(text, self.cfg)
                or nlu.extract_budget(text)
                or nlu.extract_timing(text)
                or nlu.extract_deal_type(text)
            )
            asked = int(conv["clarifying_asked"])
            if not gave_a_field:
                self.store.log_unanswered(msg.wa_id, text[:300], now)
                if asked < 1:
                    self.store.set_state(msg.wa_id, conv["state"], now, clarifying=asked + 1)
                    out.append(
                        self._say(
                            msg,
                            "I want to get this right. Are you asking about a property we have, "
                            "or something else?",
                        )
                    )
                else:
                    out.extend(self._escalate(msg, lead, "still unclear after one clarifying question"))
            else:
                missing = nlu.next_question(lead)
                if asked < self.cfg.max_clarifying_questions:
                    self.store.set_state(msg.wa_id, conv["state"], now, clarifying=asked + 1)
                    out.append(self._say(msg, self.cfg.missing_field_question(missing)))
                else:
                    out.extend(self._escalate(msg, lead, "missing details after two questions"))

        lead["score"] = nlu.score_lead(lead, self.cfg)
        self.store.save_lead(lead, now)
        return out
