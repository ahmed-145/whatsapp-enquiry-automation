"""Where a captured lead lands.

The demo writes to SQLite. A client who wants the leads in a Google Sheet gets
one line changed, not a rewrite: both sinks implement LeadSink and take the
same lead dict. docs/sheets-swap.md has the column order and the exact API
call.

SheetsSink is implemented but not exercised by the recorded run: it needs a
Google service account and a spreadsheet, which this build does not have.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone

LEAD_COLUMNS = [
    "captured_at", "wa_id", "name", "area", "budget_aed", "timing",
    "deal_type", "score", "status",
]


def sheet_row(lead: dict, captured_at: datetime | None = None) -> list:
    """One row, in LEAD_COLUMNS order. This is the sheet's header order."""
    ts = (captured_at or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    values = dict(lead)
    values.setdefault("captured_at", ts)
    return [values.get(col) if values.get(col) is not None else "" for col in LEAD_COLUMNS]


class SqliteSink:
    """The default. Writes through the Store the rest of the system uses."""

    def __init__(self, store):
        self.store = store

    def upsert_lead(self, lead: dict, now: datetime) -> None:
        self.store.save_lead(lead, now)


class SheetsSink:
    """Appends a row to a Google Sheet through the Sheets API v4.

    Needs GOOGLE_SHEETS_TOKEN (an OAuth access token with the
    spreadsheets scope) and GOOGLE_SHEET_ID, and the tab named in
    GOOGLE_SHEET_TAB (default: Leads). Not used in the recorded run.
    """

    def __init__(self, sheet_id: str | None = None, tab: str | None = None, token: str | None = None):
        self.sheet_id = sheet_id or os.environ.get("GOOGLE_SHEET_ID", "")
        self.tab = tab or os.environ.get("GOOGLE_SHEET_TAB", "Leads")
        self.token = token or os.environ.get("GOOGLE_SHEETS_TOKEN", "")
        if not self.sheet_id or not self.token:
            raise RuntimeError("SheetsSink needs GOOGLE_SHEET_ID and GOOGLE_SHEETS_TOKEN")

    def upsert_lead(self, lead: dict, now: datetime) -> None:
        row = sheet_row(lead, now)
        url = (
            f"https://sheets.googleapis.com/v4/spreadsheets/{self.sheet_id}"
            f"/values/{self.tab}!A1:append?valueInputOption=USER_ENTERED"
        )
        body = json.dumps({"values": [row]}).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=body,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                response.read()
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"Sheets append failed: HTTP {exc.code}") from exc
