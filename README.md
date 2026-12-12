# WhatsApp enquiry automation — reference build

**This is a reference build on synthetic data. There is no client, no company and no real inbox behind it.** The agency, the areas, the listings, the people and every message in the recorded run are invented. The only real numbers are the ones the code measured on its own run and the WhatsApp rates, which are sourced.

A WhatsApp enquiry system for a small property agency: it answers in seconds at any hour, asks only for what is missing, answers the eight questions the agency answers every day from a config file, captures the lead (area, budget, timing, buy or rent), offers two viewing slots and books one, sends the reminder before the viewing, and reports weekly on what came in, what was booked and what fell through.

Python 3.10+, standard library only. No install, no key, no account, no network.

```bash
make test      # stdlib unittest
make demo      # replay 43 synthetic conversations into runs/2026-12-11-run-1/
make report    # the weekly report from that run
```

The demo writes a transcript, a machine-readable run log, a leads CSV, a reminder log and a weekly report. `runs/2026-12-11-run-1/transcript.md` is the one to read.

## Try it in 30 seconds

Run `make serve` and open <http://127.0.0.1:8000>.

Type `I want to buy in Dubai Marina`, `AED 2 million`, and `next week`, then tap `1` to book a viewing.

The console is local-only and unauthenticated by design.

`/webhook` is the same path Meta calls in production. See [console routes](docs/console.md).

## What the recorded run produced

| | |
| --- | --- |
| Synthetic conversations | 43 over 5–8 Dec 2026, English and Arabic |
| Inbound messages | 65 (plus 2 webhook redeliveries) |
| Messages sent by the system | 88 to customers, 3 escalation notes to the duty agent |
| Enquiries that got a reply | 43 of 43 |
| Leads captured (at least one field) | 22 |
| Leads qualified (area + budget + timing) | 18 |
| Viewings booked | 7 |
| Reminders sent | 12 (7 at −24h, 5 at −2h, none sent twice) |
| Handed to a person | 3 |
| Opted out | 4 |
| Handled with no person involved | 40 |
| Duplicate deliveries dropped | 2 |
| Spam filtered with no reply | 1 |
| Questions it could not answer | 2, named in the weekly report |
| Whole run | 0.206 s, as recorded in `run-log.json` |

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
and the handoff number. The code does not contain a single property fact.

## Pointing it at real WhatsApp

`docs/cloud-api.md` has the full path: a Meta Business account, a permanent
system-user token, an HTTPS webhook, an approved utility template for the
reminder, and the number question. That last one is not always "get a new
number": a line already on the WhatsApp Business app can be kept through Meta's
coexistence flow, which runs through an eligible Solution Partner or Tech
Provider rather than self-service. A number on personal WhatsApp cannot be
moved, so the pilot runs on a dedicated test number. It also has the current
per-message rates (UAE service $0.0157, Egypt $0.0036 after 1,000 free service
messages a month) and, plainly, why automating a personal number with an
unofficial library gets the line banned.

## What it does not do

No language model. No listings database beyond a price range per area. No
negotiation, contracts, payment or CRM sync. No outbound marketing: it only
replies inside a conversation someone started. See `docs/design.md` for the
reasoning and the trade-offs, and `docs/manual-baseline.md` for the arithmetic
behind "it saves time".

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
