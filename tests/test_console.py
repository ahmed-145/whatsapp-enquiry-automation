import json
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

from enquiry.config import Config
from enquiry.console import ConsoleServer, render_dashboard
from enquiry.pipeline import DUBAI
from enquiry.store import Store
from enquiry.transport import build_webhook


class ConsoleTests(unittest.TestCase):
    def start_console(self):
        directory = self.enter_temp_directory()
        db = directory / "console.db"
        server = ConsoleServer(Config.load(), db, port=0)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return db, f"http://127.0.0.1:{server.server_port}"

    def enter_temp_directory(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return Path(directory.name)

    def webhook(self, url):
        payload = build_webhook("synthetic-test", "Customer", "Dubai Marina", "wamid.test",
                                datetime.now(DUBAI))
        request = Request(url + "/webhook", data=json.dumps(payload).encode(),
                          headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 200)
            return json.load(response)["replies"]

    def test_webhook_persists_lead_and_dashboard_shows_customer(self):
        db, url = self.start_console()
        self.assertTrue(self.webhook(url))
        store = Store(db)
        self.addCleanup(store.close)
        row = store.conn.execute("SELECT wa_id, area FROM leads").fetchone()
        self.assertEqual(tuple(row), ("synthetic-test", "Dubai Marina"))
        with urlopen(url + "/dashboard", timeout=5) as response:
            self.assertIn("synthetic-test", response.read().decode())

    def test_dashboard_empty_database(self):
        store = Store(self.enter_temp_directory() / "empty.db")
        self.addCleanup(store.close)
        html = render_dashboard(store, Config.load())
        for name in ("Conversations", "Leads", "Bookings", "Reminders sent",
                     "Unanswered questions", "FAQ hits", "Opt-outs"):
            self.assertIn(f"<h2>{name}</h2>", html)
        self.assertIn("<td>enquiries</td><td>0</td>", html)
        self.assertIn(">None</td>", html)

    def test_duplicate_webhook_returns_no_second_reply(self):
        db, url = self.start_console()
        self.assertTrue(self.webhook(url))
        self.assertEqual(self.webhook(url), [])
        store = Store(db)
        self.addCleanup(store.close)
        rows = store.conn.execute("SELECT direction, count(*) FROM messages GROUP BY direction")
        self.assertEqual([tuple(row) for row in rows], [("in", 1), ("out", 1)])
        self.assertEqual(len((db.parent / "outbound.jsonl").read_text().splitlines()), 1)
