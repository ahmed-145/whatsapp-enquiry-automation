# The recorded run

`runs/2026-12-11-run-1/` is one full replay of the synthetic inbox. Everything
in it was produced by `make demo`; nothing was typed by hand.

| File | What it is |
| --- | --- |
| `transcript.md` | Every conversation in order: what came in, what went out, the lead each thread produced, then the reminders |
| `run-log.json` | The same run, machine-readable, with the counts and the weekly report |
| `leads.csv` | The captured leads, in the exact column order a Google Sheet would use |
| `reminders.jsonl` | One line per reminder sent |
| `weekly-report.md` | The report the agency would get at the end of the week |

`enquiry.db`, `outbound.jsonl` and `fixtures.json` are written by the run but
not committed: the first two are derived from the transcript, and the fixtures
are regenerated deterministically by `enquiry/make_fixtures.py`.

## The numbers

43 conversations, 65 inbound messages plus 2 webhook redeliveries, 88 messages
sent to customers and 3 escalation notes to the duty agent, 12 reminders across
7 bookings, in 0.206 s of wall clock, as recorded in `run-log.json`.

- **43 of 43** enquiries got a reply.
- **22** gave at least one field (area, budget or timing); **18** gave enough to
  offer a viewing.
- **7** booked a viewing. The run sent 12 reminders: 7 at −24h and 5 at −2h. The
  two bookings for 9 December got only the −24h one, because the recorded window
  ends before their −2h moment. Re-running the reminder job never sent a second
  copy of the same reminder.
- **4** opted out, each with one confirmation and then silence.
- **3** went to a person: one asked for a human, one said "call me", one never
  became clear after the clarifying question.
- **2** webhook redeliveries were dropped, so nobody got a duplicate reply.
- **1** spam message got no reply at all.
- **2** questions had no configured answer and are named in the weekly report.

## What it got wrong

The rules misread one message. "SELL YOUR PROPERTY FAST!!! best leads in dubai,
visit cheap-deals.example" contains "visit", which is a booking keyword, so the
intent came out as `book_viewing`. The spam filter runs first and caught it, but
the near miss is why the filter exists and it is written up in `docs/design.md`
rather than hidden.

The Arabic conversations are Egyptian and Gulf phrasing written by the fixture
generator, not collected from real people. A real inbox will contain words that
are not in `enquiry/nlu.py`, and those land on the clarifying question or the
escalation, which is the designed behaviour.

## Reproducing it

```bash
python3 -m unittest discover -s tests -t .    # 62 tests
python3 -m enquiry.cli demo --out runs/2026-12-11-run-1
python3 -m enquiry.cli report --db runs/2026-12-11-run-1/enquiry.db \
    --since 2026-12-05 --until 2026-12-11T23:59:59
```

The fixtures are deterministic, so replay produces the same conversation
content. Run-specific values can change: elapsed wall-clock time, `generated_at`,
the `captured_at` timestamps in `leads.csv`, and the transcript header.
