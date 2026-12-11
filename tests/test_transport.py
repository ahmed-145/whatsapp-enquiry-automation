import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from enquiry.sinks import LEAD_COLUMNS, sheet_row
from enquiry.transport import SimulatedTransport, build_webhook, parse_webhook


class WebhookTest(unittest.TestCase):
    def test_round_trip(self):
        when = datetime(2026, 12, 5, 9, 5, tzinfo=timezone.utc)
        payload = build_webhook("+971500000001", "Sara", "hello", "wamid.1", when)
        messages = parse_webhook(payload)
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0].wa_id, "+971500000001")
        self.assertEqual(messages[0].profile_name, "Sara")
        self.assertEqual(messages[0].text, "hello")
        self.assertEqual(messages[0].message_id, "wamid.1")
        self.assertEqual(int(messages[0].timestamp.timestamp()), int(when.timestamp()))

    def test_status_callback_has_no_messages(self):
        payload = {"entry": [{"changes": [{"value": {"statuses": [{"id": "x"}]}}]}]}
        self.assertEqual(parse_webhook(payload), [])

    def test_interactive_reply_reads_the_title(self):
        payload = {
            "entry": [{"changes": [{"value": {
                "contacts": [{"profile": {"name": "Sara"}, "wa_id": "1"}],
                "messages": [{"from": "1", "id": "wamid.2", "timestamp": "0",
                              "type": "interactive",
                              "interactive": {"button_reply": {"title": "Book a viewing"}}}],
            }}]}]
        }
        messages = parse_webhook(payload)
        self.assertEqual(messages[0].text, "Book a viewing")

    def test_empty_payload(self):
        self.assertEqual(parse_webhook({}), [])


class SimulatedTransportTest(unittest.TestCase):
    def test_writes_a_transcript_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.jsonl"
            transport = SimulatedTransport(path)
            result = transport.send("+971500000001", "hello there")
            self.assertTrue(result.delivered)
            lines = path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 1)
            record = json.loads(lines[0])
            self.assertEqual(record["body"], "hello there")
            self.assertEqual(record["to"], "+971500000001")


class SinkTest(unittest.TestCase):
    def test_row_order_matches_the_sheet_header(self):
        lead = {"wa_id": "+971500000001", "name": "Sara", "area": "JVC",
                "budget_aed": 900000, "timing": "weekend", "deal_type": "buy",
                "score": 90, "status": "booked"}
        row = sheet_row(lead, datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc))
        self.assertEqual(len(row), len(LEAD_COLUMNS))
        self.assertEqual(row[LEAD_COLUMNS.index("area")], "JVC")
        self.assertEqual(row[LEAD_COLUMNS.index("budget_aed")], 900000)

    def test_missing_fields_are_blank_not_none(self):
        row = sheet_row({"wa_id": "1"}, datetime(2026, 12, 11, tzinfo=timezone.utc))
        self.assertNotIn(None, row)


if __name__ == "__main__":
    unittest.main()
