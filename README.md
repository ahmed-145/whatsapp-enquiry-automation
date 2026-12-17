# WhatsApp enquiry automation — reference build

A small property agency gets a WhatsApp enquiry at 21:40 on a Saturday.
The reply lands the next morning. By then, the person has messaged three other agencies.

A rules-based WhatsApp assistant answers property enquiries, qualifies leads and books viewings for a small agency.

**This is a reference build on synthetic data. There is no client, no company and no real inbox behind it.** The agency, the areas, the listings, the people and every message in the recorded run are invented. The only real numbers are the ones the code measured on its own run and the WhatsApp rates, which are sourced.

An incoming webhook starts the conversation. The system drops duplicate message IDs, filters spam and honours opt-outs. It answers common questions from eight configured replies and asks only for missing lead details: area, budget, timing and whether the person wants to buy or rent. It offers two viewing slots, books the one selected by `1` or `2`, and sends reminders 24 hours and 2 hours before the viewing. If it still cannot answer after one clarifying question, it hands the conversation to a person. A weekly report counts enquiries and bookings and lists unanswered questions. The system uses rules throughout, with no language model.

## Try it in 60 seconds

From the repo root with Python 3.10+ and Make, run the commands below. The demo uses the standard library and needs no dependency install, account, key, phone number or external network connection.

```bash
make test
make demo      # replay 43 synthetic conversations into runs/2026-12-11-run-1/
make serve
```

Open <http://127.0.0.1:8000>. Send `I want to buy in Dubai Marina`, then `AED 2 million`. When the two slots appear, send `1` to book the first.

The unauthenticated console binds only to `127.0.0.1`. `/webhook` is the same path Meta calls in production. See [console routes](docs/console.md).

Prefer to read the conversation? Open the [recorded transcript](runs/2026-12-11-run-1/transcript.md). The demo also writes a machine-readable run log, a leads CSV, a reminder log and a weekly report. Run `make report` to print that report.

## What the recorded run produced

| | |
| --- | --- |
| Synthetic conversations | 43 over 5–8 Dec 2026, English and Arabic |
| Inbound messages | 65 (plus 2 webhook redeliveries) |
| Messages sent by the system | 88 to customers, 3 escalation notes to the duty agent |
| Enquiries that got a reply | 43 of 43 |
| Leads captured (at least one field) | 22 |
| Leads qualified (score 50+, in practice area + budget) | 18 |
| Viewings booked | 7 |
| Reminders sent | 12 (7 at −24h, 5 at −2h, none sent twice) |
| Handed to a person | 3 |
| Opted out | 4 |
| Handled with no person involved | 40 |
| Duplicate deliveries dropped | 2 |
| Spam filtered with no reply | 1 |
| Questions it could not answer | 2, named in the weekly report |
| Wall clock for the local replay of 43 conversations | 0.206 s on the machine that recorded the run, from [`run-log.json`](runs/2026-12-11-run-1/run-log.json). WhatsApp delivery and per-reply latency were not measured. |

## How it works

```
Cloud API webhook ─▶ parse_webhook ─▶ Engine.handle
                                         ├─ dedupe by wa_message_id
                                         ├─ spam / opt-out
                                         ├─ FAQ from config (8 answers)
                                         ├─ capture area, budget, timing, buy-or-rent
                                         ├─ offer 2 viewing slots ─▶ "1"/"2" ─▶ booking
                                         ├─ budget below the cheapest unit ─▶ the real starting price
                                         └─ still unclear ─▶ one question, then a person
                              │
                              ├─ SQLite store (conversations, leads, messages, bookings, faq_hits, unanswered, events)
                              ├─ LeadSink: SQLite, or Google Sheets (documented swap)
                              ├─ reminder job at −24h and −2h
                              └─ weekly report
```

| Module | Job |
| --- | --- |
| `enquiry/transport.py` | The only place that talks to WhatsApp. `SimulatedTransport` writes a transcript; `CloudApiTransport` posts to the Graph API. Inbound is parsed from the real webhook shape in both cases |
| `enquiry/nlu.py` | Rule-based understanding: intent, area, budget, timing, buy or rent, spam |
| `enquiry/faq.py` | The eight configured answers, keyword-scored, never guessed |
| `enquiry/pipeline.py` | The state machine: new → menu → booking → booked, plus human and stopped |
| `enquiry/store.py` | SQLite schema and queries |
| `enquiry/reminders.py` | Due reminders, one per booking per offset |
| `enquiry/report.py` | Weekly counts and the questions to add to config |
| `enquiry/sinks.py` | Where a lead lands: SQLite, or a Google Sheet |
| `enquiry/make_fixtures.py` | The 43 synthetic conversations, built as Cloud API webhook bodies |
| `config/agency.json` | Everything a client would change: areas, inventory range, the eight answers, slots, reminder offsets, hours |

## Changing it for a different business

Everything customer-facing is in `config/agency.json`: the agency name, the
areas and their aliases (English and Arabic), the price range per area so the
bot can be honest about the cheapest unit, the menu, the eight questions and
answers, viewing days and times, the reminder wording per offset, opening hours
and the handoff number. The answer text lives in config. The fixture conversations
in `enquiry/make_fixtures.py` use invented property details.

## Pointing it at real WhatsApp

`docs/cloud-api.md` has the full path: a Meta Business account, a permanent
system-user token, an HTTPS webhook, an approved utility template for the
reminder, and the number question. That last one is not always "get a new
number": a line already on the WhatsApp Business app can be kept through Meta's
coexistence flow, which runs through an eligible Solution Partner or Tech
Provider rather than self-service. A number on personal WhatsApp cannot be
moved, so the pilot runs on a dedicated test number. For its worked example,
the guide used service rates of $0.0157 per message in the UAE and $0.0036 in
Egypt after 1,000 free service messages a month, taken from
[Meta’s rate card](https://developers.facebook.com/docs/whatsapp/pricing/) on
11 December 2026. The guide also explains why automating a personal number
with an unofficial library gets the line banned.

## What it does not do

No language model. No listings database beyond a price range per area. No
negotiation, contracts, payment or CRM sync. No outbound marketing: it only
replies inside a conversation someone started. See `docs/design.md` for the
reasoning and the trade-offs, and `docs/manual-baseline.md` for the arithmetic
behind "it saves time".

## What the tests cover

`make test` runs 62 tests with Python’s standard-library `unittest`. The suite has no third-party dependencies.

| File | Tests | What it checks |
| --- | ---: | --- |
| `tests/test_nlu.py` | 27 | Normalises Arabic diacritics and Arabic-Indic digits, recognises intent and opt-outs in both languages, and picks the longest matching area alias. Parses timing and budgets expressed in millions, thousands, Arabic or with a currency word. Keeps `3 bed` out of the budget field, requires shouting as well as a link for link-based spam detection, and leaves an unknown question unanswered. |
| `tests/test_pipeline.py` | 19 | Checks opening hours, including Friday afternoon closure, the menu, and reaching viewing slots without it. Covers booking with either reply, moving a booking, confirming without rebooking, and sending the below-cheapest-unit answer only once. Drops duplicate deliveries, stays silent after opt-out confirmation, sends escalations to the handoff number, gives spam no reply, and hands an unclear enquiry to a person after one clarifying question. |
| `tests/test_transport.py` | 7 | Round-trips a webhook, reads an interactive reply, ignores status callbacks and handles an empty payload. Checks the transcript line, sheet row order against the header, and blank cells for missing fields. |
| `tests/test_reminders.py` | 6 | Nothing goes out early. The 24-hour reminder fires once, the 2-hour reminder has its own wording, and past viewings and cancelled bookings are skipped. |
| `tests/test_console.py` | 3 | A webhook persists a lead that appears on the dashboard, an empty dashboard loads, and a duplicate webhook returns no second reply. |

## Layout

```
config/agency.json          the agency's own copy and settings
enquiry/                    the system
tests/                      stdlib unittest suite
docs/cloud-api.md           going live, rates, ban risk
docs/sheets-swap.md         SQLite to Google Sheets
docs/design.md              decisions and trade-offs
docs/run-log.md             the recorded run, and how to reproduce it
docs/manual-baseline.md     what the manual version costs
runs/2026-12-11-run-1/      transcript, run log, leads, reminders, weekly report
PRD.md                      the product requirements
```

MIT licensed.
