# Local enquiry console

Run `make serve` or `python -m enquiry.cli serve --port 8000 --db console.db`.
The server binds to `127.0.0.1` and writes synthetic data to the specified
SQLite database and its neighboring `outbound.jsonl`. The dashboard shows
all-time report counts and refreshes every four seconds.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/` | Customer chat. **New customer** opens an empty thread with a fresh WhatsApp ID. |
| POST | `/payload` | Build a Cloud API text webhook from `wa_id` and `text` for the chat to post to `/webhook`. |
| GET | `/webhook` | Meta verification challenge. |
| POST | `/webhook` | Handle a Cloud API webhook and return JSON with `replies` and active viewing `offers` keyed by WhatsApp ID. |
| GET | `/dashboard` | View conversations, leads, bookings, reminder history, unanswered questions, FAQ hits, opt-outs, and report counts. |
| POST | `/reset` | Delete the console's stored data and clear its outbound transcript. |

The console displays recorded reminders. The existing reminder command can
populate that history by running against the console database.
