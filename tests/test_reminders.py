import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from enquiry import reminders
from enquiry.config import Config
from enquiry.report import weekly
from enquiry.store import Store
from enquiry.transport import SimulatedTransport

DUBAI = ZoneInfo("Asia/Dubai")
NOW = datetime(2026, 12, 5, 9, 0, tzinfo=DUBAI)
VIEWING = datetime(2026, 12, 6, 10, 0, tzinfo=DUBAI)


class ReminderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "t.db")
        self.transport = SimulatedTransport(Path(self.tmp.name) / "out.jsonl")
        self.cfg = Config.load()
        self.booking = self.store.create_booking("+971500000001", "JVC", VIEWING, NOW)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_nothing_due_early(self):
        sent = reminders.send_due(self.cfg, self.store, self.transport, NOW)
        self.assertEqual(sent, [])

    def test_twenty_four_hour_reminder_fires_once(self):
        at = VIEWING - timedelta(hours=24)
        first = reminders.send_due(self.cfg, self.store, self.transport, at)
        second = reminders.send_due(self.cfg, self.store, self.transport, at + timedelta(minutes=15))
        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])
        self.assertEqual(first[0]["offset_hours"], 24)
        self.assertIn("Reminder", first[0]["body"])

    def test_two_hour_reminder_has_its_own_wording(self):
        at = VIEWING - timedelta(hours=24)
        reminders.send_due(self.cfg, self.store, self.transport, at)
        later = reminders.send_due(self.cfg, self.store, self.transport, VIEWING - timedelta(hours=2))
        self.assertEqual(len(later), 1)
        self.assertEqual(later[0]["offset_hours"], 2)
        self.assertIn("two hours", later[0]["body"])

    def test_no_reminder_after_the_viewing(self):
        sent = reminders.send_due(self.cfg, self.store, self.transport, VIEWING + timedelta(minutes=1))
        self.assertEqual(sent, [])

    def test_cancelled_booking_is_not_reminded(self):
        self.store.mark_booking_status(self.booking, "moved")
        sent = reminders.send_due(self.cfg, self.store, self.transport, VIEWING - timedelta(hours=1))
        self.assertEqual(sent, [])


class ReportTest(unittest.TestCase):
    def test_counts_reflect_what_happened(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "t.db")
            transport = SimulatedTransport(Path(tmp) / "out.jsonl")
            now = NOW
            store.record_inbound(
                type("M", (), {"message_id": "wamid.1", "wa_id": "+971500000002",
                               "text": "marina 1.2m", "timestamp": now})()
            )
            store.record_outbound("+971500000002", "thanks", now)
            lead = store.lead("+971500000002", now)
            lead.update({"area": "Dubai Marina", "budget_aed": 1200000, "score": 65,
                         "status": "booking_offered"})
            store.save_lead(lead, now)
            store.create_booking("+971500000002", "Dubai Marina", VIEWING, now)
            reminders.send_due(Config.load(), store, transport, VIEWING - timedelta(hours=2))

            data = weekly(store, NOW - timedelta(days=1), NOW + timedelta(days=3))
            self.assertEqual(data["enquiries"], 1)
            self.assertEqual(data["leads_captured"], 1)
            self.assertEqual(data["leads_qualified"], 1)
            self.assertEqual(data["bookings"], 1)
            self.assertEqual(data["reminders_sent"], 2)  # 24h and 2h both overdue at that tick
            store.close()


if __name__ == "__main__":
    unittest.main()
