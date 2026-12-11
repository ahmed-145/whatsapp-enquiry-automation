import tempfile
import unittest
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from enquiry.config import Config
from enquiry.pipeline import Engine, is_open
from enquiry.store import Store
from enquiry.transport import InboundMessage, SimulatedTransport

DUBAI = ZoneInfo("Asia/Dubai")
SATURDAY = datetime(2026, 12, 5, 10, 0, tzinfo=DUBAI)


def make_engine():
    tmp = tempfile.mkdtemp()
    store = Store(Path(tmp) / "test.db")
    transport = SimulatedTransport(Path(tmp) / "out.jsonl")
    return Engine(Config.load(), store, transport), store, transport


def send(engine, text, when=SATURDAY, wa_id="+971500000009", name="Test Person",
         message_id=None):
    return engine.handle(
        InboundMessage(
            wa_id=wa_id,
            profile_name=name,
            text=text,
            message_id=message_id or f"wamid.{uuid.uuid4().hex[:10]}",
            timestamp=when,
        )
    )


class HoursTest(unittest.TestCase):
    def test_saturday_morning_is_open(self):
        self.assertTrue(is_open(SATURDAY, Config.load()))

    def test_friday_afternoon_is_closed(self):
        friday = datetime(2026, 12, 4, 16, 0, tzinfo=DUBAI)
        self.assertFalse(is_open(friday, Config.load()))

    def test_late_night_is_closed(self):
        self.assertFalse(is_open(datetime(2026, 12, 5, 23, 41, tzinfo=DUBAI), Config.load()))


class FirstContactTest(unittest.TestCase):
    def test_greeting_gets_the_menu(self):
        engine, store, _ = make_engine()
        replies = send(engine, "hello")
        self.assertEqual(len(replies), 1)
        self.assertIn("three things", replies[0]["body"])

    def test_area_and_budget_gets_viewing_slots_without_the_menu(self):
        engine, store, _ = make_engine()
        replies = send(engine, "marina, budget 1.2m")
        self.assertEqual(len(replies), 1)
        self.assertIn("viewing slots", replies[0]["body"])
        self.assertIn("1.", replies[0]["body"])

    def test_a_question_gets_an_answer_and_the_menu(self):
        engine, store, _ = make_engine()
        replies = send(engine, "what is your commission?")
        self.assertEqual(len(replies), 2)
        self.assertIn("2%", replies[0]["body"])
        self.assertIn("three things", replies[1]["body"])
        faq_ids = [r["faq_id"] for r in store.conn.execute("SELECT faq_id FROM faq_hits")]
        self.assertEqual(faq_ids, ["commission"])

    def test_menu_choice_one_asks_for_the_area(self):
        engine, store, _ = make_engine()
        send(engine, "hello")
        replies = send(engine, "1")
        self.assertIn("Which area", replies[0]["body"])


class BookingTest(unittest.TestCase):
    def test_reply_one_books_the_offered_slot(self):
        engine, store, _ = make_engine()
        send(engine, "jvc 900k")
        replies = send(engine, "1")
        self.assertIn("Booked", replies[0]["body"])
        bookings = store.bookings()
        self.assertEqual(len(bookings), 1)
        self.assertEqual(bookings[0]["area"], "JVC")
        self.assertEqual(bookings[0]["viewing_at"], "2026-12-06T10:00:00+04:00")

    def test_reply_two_books_the_second_slot(self):
        engine, store, _ = make_engine()
        send(engine, "jvc 900k")
        send(engine, "2")
        bookings = store.bookings()
        self.assertEqual(len(bookings), 1)
        self.assertEqual(bookings[0]["viewing_at"], "2026-12-07T10:00:00+04:00")

    def test_moving_a_booking_marks_the_old_one_moved(self):
        engine, store, _ = make_engine()
        send(engine, "jvc 900k")
        send(engine, "1")
        replies = send(engine, "2", when=datetime(2026, 12, 5, 10, 5, tzinfo=DUBAI))
        self.assertIn("viewing slots", replies[0]["body"])
        send(engine, "2", when=datetime(2026, 12, 5, 10, 6, tzinfo=DUBAI))
        statuses = sorted(b["status"] for b in store.bookings())
        self.assertEqual(statuses, ["booked", "moved"])

    def test_confirming_a_booking_does_not_book_again(self):
        engine, store, _ = make_engine()
        send(engine, "jvc 900k")
        send(engine, "1")
        replies = send(engine, "1", when=datetime(2026, 12, 5, 10, 6, tzinfo=DUBAI))
        self.assertIn("Confirmed", replies[0]["body"])
        self.assertEqual(len(store.bookings()), 1)


class BudgetTest(unittest.TestCase):
    def test_below_the_cheapest_unit_gets_an_honest_answer(self):
        engine, store, _ = make_engine()
        replies = send(engine, "downtown, 800k")
        self.assertIn("lowest we have", replies[0]["body"])
        self.assertNotIn("viewing slots", replies[0]["body"])

    def test_the_honest_answer_is_only_sent_once(self):
        engine, store, _ = make_engine()
        send(engine, "downtown, 800k")
        replies = send(engine, "downtown, 750k", when=datetime(2026, 12, 5, 10, 3, tzinfo=DUBAI))
        self.assertFalse(any("lowest we have" in r["body"] for r in replies))


class SafetyTest(unittest.TestCase):
    def test_duplicate_delivery_is_dropped(self):
        engine, store, _ = make_engine()
        first = send(engine, "hello", message_id="wamid.dup")
        second = send(engine, "hello", message_id="wamid.dup")
        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])
        events = [r["kind"] for r in store.conn.execute("SELECT kind FROM events")]
        self.assertIn("duplicate_dropped", events)

    def test_opt_out_is_confirmed_then_silence(self):
        engine, store, _ = make_engine()
        replies = send(engine, "stop")
        self.assertIn("taken you off", replies[0]["body"])
        self.assertEqual(send(engine, "hello again"), [])
        self.assertEqual(send(engine, "marina 1.2m"), [])

    def test_asking_for_a_person_escalates_to_the_handoff_number(self):
        engine, store, transport = make_engine()
        replies = send(engine, "can i speak to a human")
        self.assertEqual(len(replies), 2)
        self.assertEqual(replies[1]["to"], engine.cfg.handoff_phone)
        self.assertEqual(replies[1]["kind"], "agent_note")
        self.assertIn("Escalation", replies[1]["body"])

    def test_spam_gets_no_reply(self):
        engine, store, _ = make_engine()
        replies = send(engine, "SELL YOUR PROPERTY FAST!!! visit cheap-deals.example")
        self.assertEqual(replies, [])
        status = store.lead("+971500000009", SATURDAY)["status"]
        self.assertEqual(status, "spam")

    def test_unclear_messages_escalate_after_one_question(self):
        engine, store, _ = make_engine()
        send(engine, "do you do property management for owners?")
        send(engine, "i mean taking over the listing", when=datetime(2026, 12, 5, 10, 2, tzinfo=DUBAI))
        replies = send(engine, "hello?", when=datetime(2026, 12, 5, 10, 4, tzinfo=DUBAI))
        self.assertTrue(any("Escalation" in r["body"] for r in replies))


class StoreTest(unittest.TestCase):
    def test_lead_is_created_once_and_updated(self):
        engine, store, _ = make_engine()
        send(engine, "marina 1.2m")
        send(engine, "and i want to buy", when=datetime(2026, 12, 5, 10, 2, tzinfo=DUBAI))
        rows = store.conn.execute("SELECT count(*) FROM leads").fetchone()[0]
        self.assertEqual(rows, 1)
        lead = store.lead("+971500000009", SATURDAY)
        self.assertEqual(lead["area"], "Dubai Marina")
        self.assertEqual(lead["deal_type"], "buy")


if __name__ == "__main__":
    unittest.main()
