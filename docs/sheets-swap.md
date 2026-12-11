# Swapping SQLite for a Google Sheet

The leads table is the part a sales team actually wants to look at, so the
store is written behind a one-method interface. Nothing else in the pipeline
knows where a lead lands.

## The interface

```python
# enquiry/sinks.py
class SqliteSink:
    def upsert_lead(self, lead: dict, now: datetime) -> None: ...

class SheetsSink:
    def upsert_lead(self, lead: dict, now: datetime) -> None: ...
```

Both take the same lead dict and both are called from one place. In `Engine`
that is the `sink` argument; when it is `None` the SQLite store is used
directly.

## The columns, in order

`LEAD_COLUMNS` in `enquiry/sinks.py` is the header order. Put exactly this in
row 1 of the sheet:

| captured_at | wa_id | name | area | budget_aed | timing | deal_type | score | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |

`runs/2026-12-11-run-1/leads.csv` is the same data from the recorded run, so
the sheet can be checked against it.

## Turning it on

```bash
export GOOGLE_SHEET_ID="1AbC..."          # from the sheet URL
export GOOGLE_SHEET_TAB="Leads"           # tab name, default "Leads"
export GOOGLE_SHEETS_TOKEN="ya29..."      # OAuth access token, spreadsheets scope
```

then construct the engine with `SheetsSink()` as the sink. `SheetsSink` appends
one row per lead through `values:append` with `valueInputOption=USER_ENTERED`.

Two honest caveats:

- **`SheetsSink` is not exercised by the recorded run.** This build has no
  Google service account, so the class is written and importable but its HTTP
  call has not been run. Treat the first real append as the test.
- **Append means append.** Re-running the demo against a live sheet adds the
  same leads again. For production, write the lead's `wa_id` in column B and
  update the existing row instead of appending, or keep SQLite as the source of
  truth and sync to the sheet on a schedule.

## The other way, if you would rather not hold a token

Keep SQLite as the store and have a Google Apps Script in the spreadsheet pull
from it:

1. Expose one read-only endpoint from the app (`GET /leads?since=...`) behind a
   shared secret.
2. In the sheet: Extensions -> Apps Script, then a time-driven trigger every 15
   minutes that fetches the endpoint and upserts rows by `wa_id`.

That keeps the credentials on the Google side and the database as the record.
