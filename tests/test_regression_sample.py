import json
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from enquiry import cli
from enquiry.normalize_runlog import normalize_runlog

GOLDEN = Path(__file__).parent / "golden"
RECORDED = GOLDEN.parents[1] / "runs" / "2026-12-11-run-1"


def headline_counts(log):
    counts = {key: value for key, value in log["report"].items() if type(value) is int}
    counts["conversations"] = log["conversations"]
    counts["escalation_notes"] = sum(
        reply["to"] != message["wa_id"]
        for message in log["timeline"]
        for reply in message["out"]
    )
    return counts


class SampleRegression(unittest.TestCase):
    def test_normalize_only_volatile_fields(self):
        raw = json.loads((RECORDED / "run-log.json").read_bytes())
        expected = dict(
            raw,
            generated_at="<timestamp>",
            config="<path>",
            wall_clock_seconds="<elapsed>",
        )
        self.assertEqual(normalize_runlog(RECORDED), expected)

    def test_demo_matches_recorded_run(self):
        expected = json.loads((GOLDEN / "run-summary.json").read_bytes())
        self.assertEqual(headline_counts(normalize_runlog(RECORDED)), expected)

        # The CSV records export time in UTC, independent of fixture message times.
        raw = json.loads((RECORDED / "run-log.json").read_bytes())
        export_time = datetime.fromisoformat(raw["generated_at"]).astimezone(
            timezone.utc
        )
        with TemporaryDirectory() as tmp:
            run = Path(tmp)
            with patch("enquiry.sinks.datetime") as clock, redirect_stdout(StringIO()):
                clock.now.return_value = export_time
                self.assertEqual(cli.main(["demo", "--out", tmp]), 0)

            log = normalize_runlog(run)
            self.assertEqual(headline_counts(log), expected)
            self.assertEqual(
                log["inbound_messages"],
                expected["messages_in"] + expected["duplicate_deliveries_dropped"],
            )
            self.assertEqual(
                log["outbound_messages"],
                expected["messages_out"] + expected["escalation_notes"],
            )
            for name in ("weekly-report.md", "leads.csv"):
                with self.subTest(file=name):
                    golden = (GOLDEN / name).read_bytes()
                    self.assertEqual((RECORDED / name).read_bytes(), golden)
                    self.assertEqual((run / name).read_bytes(), golden)
