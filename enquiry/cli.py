"""Command line entry points.

  python -m enquiry.cli demo      --out runs/2026-12-11-run-1
  python -m enquiry.cli reminders --db runs/2026-12-11-run-1/enquiry.db --at 2026-12-12T09:00
  python -m enquiry.cli report    --db ... --since 2026-12-05 --until 2026-12-12
  python -m enquiry.cli webhook   --port 8080
  python -m enquiry.cli serve     --port 8000 --db console.db
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from . import make_fixtures, report as report_mod, reminders as reminders_mod
from .config import Config
from .pipeline import DUBAI, Engine
from .sinks import LEAD_COLUMNS, sheet_row
from .store import Store
from .transport import SimulatedTransport, parse_webhook


def _parse_day(value: str) -> datetime:
    return datetime.fromisoformat(value).replace(tzinfo=DUBAI) if len(value) == 10 else datetime.fromisoformat(value)


def cmd_demo(args) -> int:
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config.load(args.config)
    fixtures = make_fixtures.build()
    (out_dir / "fixtures.json").write_text(
        json.dumps(fixtures, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    db_path = out_dir / "enquiry.db"
    if db_path.exists():
        db_path.unlink()
    store = Store(db_path)
    transport = SimulatedTransport(out_dir / "outbound.jsonl")
    engine = Engine(cfg, store, transport)

    started = time.perf_counter()
    timeline: list[dict] = []
    for payload in fixtures:
        for msg in parse_webhook(payload):
            replies = engine.handle(msg)
            timeline.append(
                {
                    "wa_id": msg.wa_id,
                    "name": msg.profile_name,
                    "ts": msg.timestamp.astimezone(DUBAI).isoformat(),
                    "in": msg.text,
                    "out": replies,
                }
            )

    # Reminder job. In production this is a cron every 15 minutes; here it runs
    # every 4 simulated hours so the recorded run shows both offsets firing and
    # proves the job never sends the same reminder twice.
    reminder_log: list[dict] = []
    days = sorted({datetime.fromisoformat(item["ts"]).date() for item in timeline})
    tick = datetime.fromisoformat(f"{days[0]}T00:00:00").replace(tzinfo=DUBAI)
    last_ts = datetime.fromisoformat(timeline[-1]["ts"]) + timedelta(minutes=5)
    while tick <= last_ts:
        reminder_log.extend(reminders_mod.send_due(cfg, store, transport, tick))
        tick += timedelta(hours=4)
    elapsed = time.perf_counter() - started

    since = datetime.fromisoformat(f"{days[0]}T00:00:00").replace(tzinfo=DUBAI)
    until = datetime.fromisoformat(f"{days[-1]}T23:59:59").replace(tzinfo=DUBAI)
    summary = report_mod.weekly(store, since, until, handoff_phone=cfg.handoff_phone)

    # -- artefacts --------------------------------------------------------
    leads = [dict(r) for r in store.conn.execute("SELECT * FROM leads ORDER BY created_at").fetchall()]
    with open(out_dir / "leads.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(LEAD_COLUMNS)
        for lead in leads:
            writer.writerow(sheet_row(lead))

    (out_dir / "weekly-report.md").write_text(report_mod.render_markdown(summary), encoding="utf-8")

    with open(out_dir / "reminders.jsonl", "w", encoding="utf-8") as fh:
        for row in reminder_log:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    run_log = {
        "run_id": out_dir.name,
        "generated_at": datetime.now(DUBAI).isoformat(),
        "config": str(cfg.path),
        "wall_clock_seconds": round(elapsed, 3),
        "conversations": len({item["wa_id"] for item in timeline}),
        "inbound_messages": len(timeline),
        "outbound_messages": len(transport.sent),
        "reminders": reminder_log,
        "report": summary,
        "timeline": timeline,
    }
    (out_dir / "run-log.json").write_text(
        json.dumps(run_log, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Transcript, in the order things actually happened.
    lines = ["# Recorded run", ""]
    lines.append(f"{run_log['conversations']} conversations, {run_log['inbound_messages']} inbound messages, "
                 f"{run_log['outbound_messages']} messages sent, {len(reminder_log)} reminders, "
                 f"{elapsed:.2f} s wall clock.")
    lines.append("")
    current = None
    for item in timeline:
        if item["wa_id"] != current:
            lead = next((lead_row for lead_row in leads if lead_row["wa_id"] == item["wa_id"]), {})
            current = item["wa_id"]
            lines.append("")
            lines.append(f"## {item['name']} ({item['wa_id']})")
            lines.append(f"lead: area={lead.get('area') or '-'} budget={lead.get('budget_aed') or '-'} "
                         f"timing={lead.get('timing') or '-'} deal={lead.get('deal_type') or '-'} "
                         f"score={lead.get('score')} status={lead.get('status')}")
        clock = datetime.fromisoformat(item["ts"]).strftime("%a %d %b %H:%M")
        lines.append(f"- **{clock}** in: {item['in']}")
        for reply in item["out"]:
            target = "" if reply["to"] == item["wa_id"] else f" -> {reply['to']}"
            body = reply["body"].replace("\n", " / ")
            lines.append(f"- **{clock}** out{target}: {body}")
    for row in reminder_log:
        lines.append(f"- **reminder** {row['sent_at'][:16]} -> {row['wa_id']}: {row['body']}")
    (out_dir / "transcript.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({k: v for k, v in run_log.items() if k != "timeline"}, ensure_ascii=False, indent=2))
    store.close()
    return 0


def cmd_reminders(args) -> int:
    cfg = Config.load(args.config)
    store = Store(args.db)
    now = _parse_day(args.at)
    transport = SimulatedTransport(Path(args.db).parent / "outbound.jsonl")
    sent = reminders_mod.send_due(cfg, store, transport, now)
    print(json.dumps(sent, ensure_ascii=False, indent=2))
    store.close()
    return 0


def cmd_report(args) -> int:
    store = Store(args.db)
    data = report_mod.weekly(store, _parse_day(args.since), _parse_day(args.until), args.handoff)
    print(report_mod.render_markdown(data))
    store.close()
    return 0


def cmd_webhook(args) -> int:
    """Minimal webhook receiver for the real Cloud API (docs/cloud-api.md)."""
    cfg = Config.load(args.config)
    store = Store(args.db)
    engine = Engine(cfg, store, SimulatedTransport(Path(args.db).parent / "outbound.jsonl"))

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # Meta's verification handshake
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

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(length) or b"{}")
            for msg in parse_webhook(payload):
                engine.handle(msg)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

    print(f"listening on :{args.port}, webhook path /webhook")
    HTTPServer(("0.0.0.0", args.port), Handler).serve_forever()
    return 0


def cmd_serve(args) -> int:
    from .console import serve

    return serve(Config.load(args.config), args.db, args.port)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="enquiry")
    parser.add_argument("--config", default=None)
    sub = parser.add_subparsers(dest="command", required=True)

    p_demo = sub.add_parser("demo", help="run the recorded demo on synthetic conversations")
    p_demo.add_argument("--out", default="runs/latest")
    p_demo.set_defaults(func=cmd_demo)

    p_rem = sub.add_parser("reminders", help="send any due viewing reminders")
    p_rem.add_argument("--db", required=True)
    p_rem.add_argument("--at", required=True)
    p_rem.set_defaults(func=cmd_reminders)

    p_rep = sub.add_parser("report", help="weekly report from the database")
    p_rep.add_argument("--db", required=True)
    p_rep.add_argument("--since", required=True)
    p_rep.add_argument("--until", required=True)
    p_rep.add_argument("--handoff", default="")
    p_rep.set_defaults(func=cmd_report)

    p_wh = sub.add_parser("webhook", help="run a webhook receiver")
    p_wh.add_argument("--port", type=int, default=8080)
    p_wh.add_argument("--db", default="webhook.db")
    p_wh.set_defaults(func=cmd_webhook)

    p_serve = sub.add_parser("serve", help="run the local enquiry console")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--db", default="console.db")
    p_serve.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
