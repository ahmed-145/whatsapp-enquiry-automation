# Design notes

## Rules, not a model

Every decision the bot makes is a function in this repo. The reason is not
purity: a property agency owner has to be able to answer "why did it say that"
when a client complains, and a rule set can be read in an afternoon. It also
means the demo runs with no key, no account and no network, and the recorded
run is reproducible.

The cost of that choice is brittleness. The rules understand the phrasings in
`enquiry/nlu.py` and the aliases in `config/agency.json`. A person who writes
"looking for something for the family, near the water, budget flexible" gets a
clarifying question, not a booking. In the recorded run the rules misread one
message: "SELL YOUR PROPERTY FAST!!!" contains the word "visit", which is a
booking keyword. The spam filter catches that message before the intent is
used, but the near miss is real and is why the spam filter exists.

Where a model would earn its place, in order:

1. `nlu.py` — free-text slots ("near the water", "the one with the big
   balcony"). Replace `extract_area` / `extract_budget` / `extract_timing` with
   a single structured call and keep the same signatures.
2. `faq.py` — matching a question to one of eight answers when the wording is
   far from the configured aliases.
3. Summarising a long thread before escalating it to a person.

None of those change the pipeline: `Engine.handle()` takes slots and an intent,
not a model response.

## SQLite first, Sheets second

SQLite is the source of truth because the weekly report is a set of SQL
queries. If the leads lived in a sheet, the report would be a second
implementation of the same logic and the two would drift. `LeadSink` keeps the
sheet as a mirror, which is what a sales team actually wants: a view, not a
database. See `docs/sheets-swap.md`.

## Idempotency everywhere

Two places where the same thing can arrive twice:

- **Webhooks.** Meta retries. `messages.wa_message_id` is the primary key, so a
  repeated delivery is dropped before anything else happens, and counted in the
  report.
- **Reminders.** A job that runs every 15 minutes sees the same booking about
  96 times on the day of the viewing. `reminders_sent(booking_id,
  offset_hours)` is a primary key, so each offset fires once.

The recorded run proves both: 2 duplicate deliveries dropped, 12 reminders for
7 bookings across two offsets, 0 duplicates.

## Silence as a feature

Three cases where the right answer is to say nothing or to say it once:

- **Opt-out.** One confirmation, then never again. Later messages are logged
  and ignored, not answered with "you have been unsubscribed" every time.
- **Spam.** No reply at all. Replying confirms a live number and buys more spam.
- **A budget that cannot reach the area.** Said once, with the real starting
  price. Saying it on every message would be nagging.

## The escalation ladder

The bot is allowed to be unsure, and it is not allowed to guess twice:

1. Missing field -> ask for the first missing one (area, then budget, then
   timing).
2. Message with no fields and no matching answer -> one clarifying question.
3. Still unclear -> hand over, with a summary message to the duty agent's
   WhatsApp containing the lead fields and the last message.

In the recorded run: 43 enquiries, 40 handled with no person involved, 3 handed
over (one asked for a human, one said "call me", one never became clear).

## Time

Every timestamp is stored with its offset, and all scheduling happens in
`Asia/Dubai`. Viewing slots come from `config.agency.json` (`offsets_days`,
`times`) and are skipped when the agency is closed, which is why Friday
afternoons never get offered. The reminder job takes `now` as an argument
rather than reading the clock, so the whole run is deterministic and testable.

## What is deliberately missing

- **A listings database.** The `inventory` block in config is a price range per
  area and deal type. It exists so the bot can be honest about the cheapest
  unit; it is not a property catalogue and the bot never names a specific unit.
- **Calendar writes.** A booking is a row in `bookings`. Pushing it to a Google
  Calendar is the obvious next step and would be one adapter.
- **Multi-agent routing.** One WhatsApp number, one duty agent. A branch with
  five agents needs an assignment rule (round-robin, or by area) and a way to
  see who owns which thread; the `conversations.state = 'human'` row is the
  hook for it.
