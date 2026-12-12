"""Local customer chat and SQLite dashboard."""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

from .config import REPO_ROOT, Config
from .pipeline import DUBAI, Engine
from .report import weekly
from .store import Store
from .transport import SimulatedTransport, build_webhook, parse_webhook


DASHBOARD_QUERIES = (
    ("Conversations", "SELECT wa_id, profile_name, state FROM conversations ORDER BY created_at, wa_id"),
    ("Leads", """SELECT wa_id, area, budget_aed, timing, deal_type, score, status
                 FROM leads ORDER BY created_at, wa_id"""),
    ("Bookings", """SELECT b.id, b.wa_id, b.area, b.viewing_at, b.status,
                           count(r.offset_hours) AS reminders_sent
                    FROM bookings b LEFT JOIN reminders_sent r ON r.booking_id = b.id
                    GROUP BY b.id ORDER BY b.viewing_at, b.id"""),
    ("Reminders sent", """SELECT booking_id, offset_hours, sent_at
                          FROM reminders_sent ORDER BY sent_at, booking_id"""),
    ("Unanswered questions", "SELECT wa_id, body, ts FROM unanswered ORDER BY ts, id"),
    ("FAQ hits", "SELECT wa_id, faq_id, ts FROM faq_hits ORDER BY ts, id"),
    ("Opt-outs", "SELECT wa_id, ts FROM events WHERE kind = 'opt_out' ORDER BY ts, id"),
)


def table(title, headings, rows):
    def cell(value):
        return escape(str(value)) if value is not None else "—"

    header = "".join(f"<th>{cell(heading)}</th>" for heading in headings)
    body = "".join("<tr>" + "".join(f"<td>{cell(value)}</td>" for value in row) + "</tr>"
                   for row in rows)
    if not body:
        body = f'<tr><td colspan="{len(headings)}">None</td></tr>'
    return (f"<h2>{escape(title)}</h2><div class='scroll'><table>"
            f"<thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></div>")


def render_dashboard(store: Store, cfg: Config) -> str:
    counts = weekly(store, datetime.min, datetime.max, handoff_phone=cfg.handoff_phone)
    sections = [table("Report counts · all time", ("Metric", "Count"),
                      [(key.replace("_", " "), value) for key, value in counts.items()
                       if isinstance(value, int)])]
    sections.append(table("FAQ totals", ("FAQ", "Hits"), counts["faq_hits"].items()))
    for title, query in DASHBOARD_QUERIES:
        cursor = store.conn.execute(query)
        headings = [column[0].replace("_", " ") for column in cursor.description]
        sections.append(table(title, headings, cursor))
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="4"><title>Enquiry dashboard</title>
<style>
body { font: 16px system-ui, sans-serif; color: #18332e; background: #eef4f1;
       max-width: 72rem; margin: 2rem auto; padding: 0 1rem }
a { color: #145f50 } .scroll { overflow-x: auto }
table { width: 100%; border-collapse: collapse; background: white }
th, td { text-align: left; padding: .55rem .8rem; border-bottom: 1px solid #dce8e2 }
th { background: #dce8e2 } td { overflow-wrap: anywhere }
</style><a href="/">Customer chat</a><h1>Enquiry dashboard</h1>
""" + "".join(sections) + "</html>"


CHAT = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__AGENCY__</title>
<style>
* { box-sizing: border-box }
body { margin: 0; padding: 1rem; background: #dce9e4; color: #18332e;
       font: 16px system-ui, sans-serif; min-height: 100dvh; display: grid; place-items: center }
.phone { width: min(100%, 28rem); height: min(46rem, calc(100dvh - 2rem));
         background: #f4f7f5; border: 5px solid #18332e; border-radius: 1.8rem;
         overflow: hidden; display: flex; flex-direction: column;
         box-shadow: 0 16px 45px #18332e33 }
header { background: #145f50; color: white; padding: 1rem }
h1 { margin: 0 0 .5rem; font-size: 1.2rem }
nav { display: flex; align-items: center; justify-content: space-between; gap: .75rem }
nav a { color: white }
#thread { padding: .8rem; flex: 1; overflow: auto; display: flex;
          flex-direction: column; gap: .55rem }
.bubble { margin: 0; background: white; align-self: flex-start; max-width: 90%;
          padding: .65rem .8rem; border-radius: .9rem .9rem .9rem .2rem;
          white-space: pre-wrap; overflow-wrap: anywhere }
.out { align-self: flex-end; background: #d3eedc; border-radius: .9rem .9rem .2rem .9rem }
form { display: flex; gap: .45rem; background: white; padding: .65rem }
input, button { font: inherit; border: 1px solid #418675; border-radius: .6rem;
                padding: .5rem .7rem }
input { flex: 1; min-width: 0 }
button { background: #145f50; color: white; cursor: pointer }
button:disabled { opacity: .6; cursor: wait }
#slots button { margin-right: .45rem; min-width: 2.75rem }
#status { margin: 0; padding: 0 .65rem; color: #8c2a26; background: white }
</style>
<main class="phone">
<header><h1>__AGENCY__</h1><nav><a href="/dashboard">Dashboard</a>
<button type="button" id="new">New customer</button></nav></header>
<section id="thread" role="log" aria-label="Conversation"></section>
<p id="status" role="status"></p>
<form><input aria-label="Message" placeholder="Type a message" required autocomplete="off">
<button id="send">Send</button></form>
</main>
<script>
const thread = document.querySelector('#thread');
const form = document.querySelector('form');
const input = document.querySelector('input');
const send = document.querySelector('#send');
const status = document.querySelector('#status');
const newCustomer = document.querySelector('#new');
let waId;
let busy = false;

function startCustomer() {
    waId = 'synthetic-' + crypto.randomUUID();
    thread.replaceChildren();
    status.textContent = '';
    input.value = '';
    input.focus();
}

function bubble(text, outgoing) {
    const item = document.createElement('p');
    item.className = outgoing ? 'bubble out' : 'bubble';
    item.textContent = text;
    thread.append(item);
}

async function post(path, data) {
    const response = await fetch(path, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(data)
    });
    if (!response.ok) throw new Error('HTTP ' + response.status);
    return response.json();
}

async function sendMessage(text) {
    if (!text || busy) return;
    busy = true;
    send.disabled = newCustomer.disabled = true;
    status.textContent = '';
    try {
        const payload = await post('/payload', {wa_id: waId, text});
        const result = await post('/webhook', payload);
        thread.querySelector('#slots')?.remove();
        bubble(text, true);
        input.value = '';
        for (const reply of result.replies) {
            if (reply.to === waId && reply.kind !== 'agent_note') bubble(reply.body, false);
        }
        const offers = result.offers[waId] || [];
        if (offers.length) {
            const controls = document.createElement('div');
            controls.id = 'slots';
            offers.forEach((offer, index) => {
                const choice = String(index + 1);
                const button = document.createElement('button');
                button.textContent = choice;
                button.setAttribute('aria-label', choice + ': ' + offer.label);
                button.onclick = () => sendMessage(choice);
                controls.append(button);
            });
            thread.append(controls);
        }
        thread.scrollTop = thread.scrollHeight;
    } catch (error) {
        status.textContent = 'Could not send the message. ' + error.message;
    } finally {
        busy = send.disabled = newCustomer.disabled = false;
        input.focus();
    }
}

form.addEventListener('submit', event => {
    event.preventDefault();
    sendMessage(input.value.trim());
});
newCustomer.addEventListener('click', startCustomer);
startCustomer();
</script></html>
"""


class ConsoleServer(ThreadingHTTPServer):
    # Wait for request handlers before closing the database worker.
    daemon_threads = False

    def __init__(self, cfg: Config, db: str | Path = "console.db", port: int = 8000):
        self.cfg = cfg
        db = Path(db).resolve()
        self.transcript = (db.parent / "outbound.jsonl").resolve()
        runs = (REPO_ROOT / "runs").resolve()
        if db.is_relative_to(runs) or self.transcript.is_relative_to(runs):
            raise ValueError("The console database and transcript must be outside runs/")
        if db == self.transcript:
            raise ValueError("The database and transcript must use different files")
        super().__init__(("127.0.0.1", port), ConsoleHandler)
        self.worker = ThreadPoolExecutor(max_workers=1)
        try:
            self.engine = self.worker.submit(self._open_engine, db).result()
        except Exception:
            self.server_close()
            raise

    def _open_engine(self, db):
        store = Store(db)
        try:
            return Engine(self.cfg, store, SimulatedTransport(self.transcript))
        except Exception:
            store.close()
            raise

    def server_close(self):
        super().server_close()
        if hasattr(self, "worker"):
            if hasattr(self, "engine"):
                self.worker.submit(self.engine.store.close).result()
                del self.engine
            self.worker.shutdown()

    def handle_webhook(self, messages):
        replies = []
        offers = {}
        store = self.engine.store
        for message in messages:
            replies.extend(self.engine.handle(message))
            row = store.conn.execute(
                "SELECT state FROM conversations WHERE wa_id = ?", (message.wa_id,)
            ).fetchone()
            if row and row["state"] == "booking":
                offers[message.wa_id] = store.offer(message.wa_id)
            else:
                offers.pop(message.wa_id, None)
        return {"replies": replies, "offers": offers}

    def reset(self):
        with self.engine.store.conn as conn:
            for name in ("reminders_sent", "bookings", "unanswered", "faq_hits",
                         "events", "messages", "leads", "conversations", "sqlite_sequence"):
                conn.execute(f"DELETE FROM {name}")
            self.transcript.write_text("", encoding="utf-8")
        self.engine.transport.sent.clear()


class ConsoleHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def _send(self, body: bytes, content_type: str):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.partition("?")[0]
        cfg = self.server.cfg
        if path == "/":
            page = CHAT.replace("__AGENCY__", escape(cfg.agency_name))
        elif path == "/dashboard":
            page = self.server.worker.submit(render_dashboard, self.server.engine.store, cfg).result()
        elif path == "/webhook":
            token = cfg.data["business"].get("webhook_verify_token", "")
            query = self.path.split("?", 1)[1] if "?" in self.path else ""
            params = dict(part.split("=", 1) for part in query.split("&") if "=" in part)
            if params.get("hub.mode") == "subscribe" and params.get("hub.verify_token") == token:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(params.get("hub.challenge", "").encode())
                return
            self.send_response(403)
            self.end_headers()
            return
        else:
            self.send_error(404)
            return
        self._send(page.encode(), "text/html; charset=utf-8")

    def do_POST(self):
        path = self.path.partition("?")[0]
        if path not in ("/webhook", "/payload", "/reset"):
            self.send_error(404)
            return
        origin = self.headers.get("Origin")
        host = f"127.0.0.1:{self.server.server_port}"
        if origin and origin != f"http://{host}":
            self.send_error(403)
            return

        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 <= length <= 2_000_000:
                self.send_error(413)
                return
            payload = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(payload, dict):
                raise ValueError("Expected a JSON object")
            if path == "/payload":
                wa_id, message = payload["wa_id"], payload["text"]
                if not isinstance(wa_id, str) or not isinstance(message, str):
                    raise ValueError("Expected string fields")
                result = build_webhook(wa_id, "Customer", message, f"wamid.{uuid4().hex}",
                                       datetime.now(DUBAI))
            elif path == "/webhook":
                messages = parse_webhook(payload)
            else:
                result = {}
        except (ValueError, TypeError, AttributeError, KeyError, OverflowError, OSError):
            self.send_error(400)
            return

        if path == "/webhook":
            result = self.server.worker.submit(self.server.handle_webhook, messages).result()
        elif path == "/reset":
            self.server.worker.submit(self.server.reset).result()
        self._send(json.dumps(result, ensure_ascii=False).encode(), "application/json; charset=utf-8")


def serve(cfg: Config, db: str | Path = "console.db", port: int = 8000) -> int:
    with ConsoleServer(cfg, db, port) as server:
        print(f"Console running at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0
