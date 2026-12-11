# PRD — WhatsApp enquiry automation for a small property agency

**Version:** 1.0 · **Date:** 11 December 2026 · **Owner:** Ahmed Mahmoud Abbas
**Status:** reference build on synthetic data. No client, no company, no testimonial. The agency, the listings, the people and the conversations in the recorded run are all invented.

## 1. The problem

A small brokerage in Dubai pays for leads and then loses the first ten minutes of them. An enquiry arrives on WhatsApp at 21:40, after the office has closed, and gets answered the next morning by whoever remembers. The person who asked about a two-bed in Business Bay has already messaged three other agencies, so the reply that lands first usually gets the viewing. The details the person gave (area, budget, when) live in one agent's phone, never in a spreadsheet, so nobody can say at the end of the month how many enquiries came in, how many turned into viewings, or which questions keep coming up. And the viewing itself is the part that gets dropped: booked on WhatsApp, no reminder, no show.

This build answers every enquiry in seconds, asks only for what is missing, answers the eight questions the agency answers every day from a config file, logs every enquiry and every captured field to a database that can be mirrored to a Google Sheet, and sends the viewing reminder without anyone remembering to.

## 2. Who it is for

A property agency or a clinic-sized business with one WhatsApp number, one to five agents, and no developer on staff. In this build: Marina & Co. Properties, a fictional Dubai brokerage covering Dubai Marina, JVC, Business Bay, Downtown, JBR and Dubai Hills. The same code serves the clinic pitch with a different `config/agency.json`: the areas become services, the FAQ becomes opening hours and insurance, the reminder becomes an appointment reminder.

## 3. The enquiry flow, end to end

```
person messages the business number
        │
        ▼
Meta Cloud API  ──webhook──▶  parse_webhook()        (same JSON in simulation and in production)
        │
        ▼
pipeline.handle(message)
        │
        ├─ duplicate message id?           → drop, log, stop
        ├─ obvious spam?                   → no reply, log, stop
        ├─ "stop" / "unsubscribe"?         → confirm once, never message again
        │
        ├─ answer an FAQ from config       → the 8 configured answers
        │
        ├─ capture area / budget / timing / buy-or-rent from the text
        │
        ├─ enough to book?                 → offer two viewing slots
        │      └─ "1" / "2"                → booking recorded, confirmation sent
        ├─ budget below the cheapest unit? → say the real starting price, once
        ├─ first contact, nothing captured → the 3-line menu
        └─ still unclear after one question→ hand the thread to a person
        │
        ▼
store (SQLite): conversations, leads, messages, bookings, faq_hits, unanswered, events
        │
        ├─ LeadSink → SQLite (default) or Google Sheets (documented swap)
        ├─ reminder job  → -24h and -2h before a viewing, once each
        └─ weekly report → enquiries, replies, leads, bookings, what fell through
```

## 4. What the system does at each step

| Step | Behaviour | Where it lives |
| --- | --- | --- |
| Receive | Accepts the Cloud API webhook body, reads text and button replies, ignores delivery receipts | `enquiry/transport.py` |
| Deduplicate | Meta retries webhooks; a repeated `wa_message_id` is dropped and counted | `enquiry/store.py` |
| Understand | Rule-based English + Arabic: intent, area (longest alias wins), budget (needs a multiplier or a currency), timing, buy or rent | `enquiry/nlu.py` |
| Answer | Eight configured questions, keyword-scored, never guessed when nothing matches | `enquiry/faq.py`, `config/agency.json` |
| Capture | Every field written to the lead on the message that supplied it; a 0-100 score from what was actually given | `enquiry/pipeline.py` |
| Book | Two slots from the configured days and times, skipping closed hours; "1" or "2" books; a later move marks the old booking moved | `enquiry/pipeline.py` |
| Log | Every inbound and outbound message, every FAQ hit, every unanswered question, every escalation | `enquiry/store.py` |
| Remind | -24h and -2h before the viewing, each sent once, wording per offset | `enquiry/reminders.py` |
| Report | Weekly counts and the questions to add to config next | `enquiry/report.py` |
| Escalate | One clarifying question, then a summary message to the duty agent's number with the lead fields | `enquiry/pipeline.py` |

## 5. What it deliberately does not do

- **No language model.** Every decision is a rule in the repo. A client can read why the bot said what it said, and the demo runs offline and deterministically. A model can replace `nlu.py` or `faq.py` later without touching the pipeline.
- **No property listings database.** Inventory is a small table in config (area, deal type, price from/to, count). It exists so the bot can say "the lowest we have in Marina is about AED 1.1m" honestly instead of inventing a listing.
- **No negotiation, no offers, no contracts.** Anything about price, paperwork or money goes to a person.
- **No payment, no CRM sync, no calendar write.** The booking lives in the store; pushing it to Google Calendar is a documented next step, not part of this build.
- **No outbound marketing.** The system only replies inside a conversation someone started. Nothing here can send a cold template message.
- **No answering outside the eight configured questions.** Unmatched questions are logged for the owner to add, not improvised.

## 6. Failure paths, and what happens

| Failure | What the system does |
| --- | --- |
| Meta redelivers a webhook | Same message id is dropped; the person sees one reply, not two |
| Person says "stop", in English or Arabic | One confirmation, then silence for good; later messages are logged and ignored |
| Message is cold spam | No reply at all (answering confirms a live number), logged and counted |
| Person asks something not configured | One clarifying question, then a handover to the duty agent with the lead summary |
| Budget below the cheapest unit in the area | Says the real starting price once, offers the nearest area, does not offer a viewing it cannot deliver |
| No area, budget or timing yet | Asks for the first missing field, in the order a person would ask it |
| Person gives two areas in one message | Longest alias wins (JVC beats "bay"); the next message usually settles it |
| Booking moved | Old booking marked `moved`, new one created, reminder schedule follows the new time |
| Reminder job runs every 15 minutes | Each (booking, offset) pair is recorded once, so one reminder per offset, not ninety-six |
| Cloud API returns 429 or 5xx | One retry after 2 seconds, then the send is recorded as failed with the reason |
| Webhook arrives out of hours | Still answered in seconds; the escalation message says when the team is back |

## 7. Running cost, honestly

Pricing checked against Meta's published rate card on 11 December 2026 (rates effective 1 October 2026, next change 1 January 2027):

- Meta charges **per message**, not per conversation (that changed on 1 July 2025).
- **Service messages** (replies inside the 24-hour customer service window) cost **$0.0157 each in the UAE** and **$0.0036 each in Egypt**, after a **free tier of 1,000 service messages per business phone number per month**.
- **Utility templates** (a reminder sent outside that 24-hour window) cost the same as utility: **$0.0157 in the UAE**, **$0.0036 in Egypt**, and are free when sent inside an open window.

As a worked scenario rather than a quote: 43 enquiries in the recorded four-day window is about 320 a month, two replies each, so about 640 service messages, inside the 1,000 free tier, which means $0 for replies. Around 100 delivered utility reminders to UAE numbers at $0.0157 is about **$1.60 a month**. That figure is an example, not a quote: the recipient market (Egypt is $0.0036 a message), the real mix of service and template messages, where the webhook is hosted, and anything a Solution Partner or Tech Provider charges on top all move it. The demo itself runs on a laptop for nothing.

What is not free: the Meta business account is free, the phone number is not necessarily (a business line costs whatever the carrier charges), and someone has to approve the reminder template once.

## 8. What a real deployment needs (and why a personal number is not an option)

1. A Meta Business account, business-verified, with the WhatsApp product added.
2. A phone number for the business. If the agency already uses the WhatsApp Business app, Meta's coexistence flow can connect that same number to the Cloud API and keep the chat history in sync, but it runs through an eligible Solution Partner or Tech Provider, needs Business app 2.24.17 or higher, and caps a number used by both apps at 20 messages per second. A number on personal WhatsApp cannot be moved: use a separate business line, or a dedicated test number for a pilot.
3. A permanent system-user token and the `phone_number_id` (the code reads both from environment variables).
4. A public HTTPS endpoint for the webhook, plus the verify token handshake (`enquiry/cli.py webhook` implements it).
5. An approved **utility template** for the reminder, since a reminder 24 hours before a viewing is outside the 24-hour window.

Linking a personal WhatsApp number and automating it with an unofficial library breaks WhatsApp's terms: the Messaging Guidelines list "unofficial clients, bulk messaging, auto-messaging ... or automation" as adversarial behaviour, and WhatsApp's own help centre says accounts doing automated messaging are banned. The line that gets banned is the owner's own phone.

## 9. How this build is judged

- 43 synthetic conversations through the pipeline in one recorded run, every reply in the transcript.
- Zero unanswered messages that a person would have answered, or the unanswered ones named in the weekly report.
- No duplicate reply on a redelivered webhook.
- One reminder per booking per offset, proven by re-running the job.
- The weekly report's numbers all come from queries, so they can be checked against the database.
- The whole thing runs with `python3` and the standard library: no install, no key, no account.
