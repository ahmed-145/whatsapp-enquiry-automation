"""The one place that talks to WhatsApp.

Two implementations of the same interface:

  SimulatedTransport  no network. Every outbound message is appended to a JSONL
                      transcript, so a run can be replayed and audited.
  CloudApiTransport   the real thing: POST to the WhatsApp Cloud API.

Inbound is the same shape either way. parse_webhook() consumes the exact JSON
body Meta posts to your webhook, and the simulator builds its payloads with
build_webhook() instead of inventing a private format. That is what makes the
switch a configuration change instead of a rewrite.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

GRAPH_VERSION = "v23.0"
GRAPH_URL = "https://graph.facebook.com/{version}/{phone_number_id}/messages"


@dataclass
class InboundMessage:
    wa_id: str
    profile_name: str
    text: str
    message_id: str
    timestamp: datetime
    message_type: str = "text"


@dataclass
class SendResult:
    delivered: bool
    message_id: str
    to: str
    body: str
    error: str | None = None


def build_webhook(
    wa_id: str,
    profile_name: str,
    text: str,
    message_id: str,
    timestamp: datetime,
    phone_number_id: str = "000000000000000",
) -> dict:
    """The Cloud API webhook body for one inbound text message.

    Used by the fixture generator so the simulated path carries the same JSON
    a real webhook carries, field for field.
    """
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "000000000000000",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": "971500000000",
                                "phone_number_id": phone_number_id,
                            },
                            "contacts": [
                                {"profile": {"name": profile_name}, "wa_id": wa_id}
                            ],
                            "messages": [
                                {
                                    "from": wa_id,
                                    "id": message_id,
                                    "timestamp": str(int(timestamp.timestamp())),
                                    "type": "text",
                                    "text": {"body": text},
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }


def parse_webhook(payload: dict) -> list[InboundMessage]:
    """Normalise a Cloud API webhook body into inbound messages.

    Status callbacks (delivered/read receipts) carry no message and are
    dropped; interactive replies are read as their title text.
    """
    out: list[InboundMessage] = []
    for entry in payload.get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            value = change.get("value", {}) or {}
            names = {
                c.get("wa_id"): (c.get("profile") or {}).get("name", "")
                for c in value.get("contacts", []) or []
            }
            for m in value.get("messages", []) or []:
                mtype = m.get("type", "text")
                if mtype == "text":
                    text = (m.get("text") or {}).get("body", "")
                elif mtype == "interactive":
                    inter = m.get("interactive") or {}
                    reply = inter.get("button_reply") or inter.get("list_reply") or {}
                    text = reply.get("title", "")
                elif mtype == "button":
                    text = (m.get("button") or {}).get("text", "")
                else:
                    text = ""
                out.append(
                    InboundMessage(
                        wa_id=m.get("from", ""),
                        profile_name=names.get(m.get("from"), ""),
                        text=text,
                        message_id=m.get("id", ""),
                        timestamp=datetime.fromtimestamp(
                            int(m.get("timestamp", 0)), tz=timezone.utc
                        ),
                        message_type=mtype,
                    )
                )
    return out


class SimulatedTransport:
    """Writes outbound messages to a transcript instead of sending them."""

    def __init__(self, transcript_path: str | Path):
        self.path = Path(transcript_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("", encoding="utf-8")
        self.sent: list[dict] = []

    def send(self, to: str, text: str, kind: str = "text", now: datetime | None = None) -> SendResult:
        mid = f"sim-{len(self.sent) + 1:04d}"
        record = {
            "ts": (now or datetime.now(timezone.utc)).isoformat(),
            "to": to,
            "kind": kind,
            "body": text,
            "message_id": mid,
            "delivered": True,
        }
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.sent.append(record)
        return SendResult(True, mid, to, text)


class CloudApiTransport:
    """Real WhatsApp Cloud API. Reads two environment variables.

    WHATSAPP_TOKEN            permanent token for a system user
    WHATSAPP_PHONE_NUMBER_ID  the business number's phone_number_id

    Nothing in the demo run uses this class; it exists so the swap is visible
    in the code rather than described in a doc (see docs/cloud-api.md).
    """

    def __init__(self, token: str | None = None, phone_number_id: str | None = None):
        self.token = token or os.environ.get("WHATSAPP_TOKEN", "")
        self.phone_number_id = phone_number_id or os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
        if not self.token or not self.phone_number_id:
            raise RuntimeError(
                "CloudApiTransport needs WHATSAPP_TOKEN and WHATSAPP_PHONE_NUMBER_ID"
            )

    def send(self, to: str, text: str, kind: str = "text", now: datetime | None = None) -> SendResult:
        body = json.dumps(
            {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": to,
                "type": "text",
                "text": {"preview_url": False, "body": text},
            }
        ).encode("utf-8")
        url = GRAPH_URL.format(version=GRAPH_VERSION, phone_number_id=self.phone_number_id)
        for attempt in (1, 2):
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
                    payload = json.loads(response.read().decode("utf-8"))
                mid = (payload.get("messages") or [{}])[0].get("id", "")
                return SendResult(True, mid, to, text)
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:300]
                # 429 and 5xx are worth one retry; 4xx is a bug or a bad number.
                if attempt == 1 and (exc.code == 429 or exc.code >= 500):
                    time.sleep(2)
                    continue
                return SendResult(False, "", to, text, f"HTTP {exc.code}: {detail}")
            except urllib.error.URLError as exc:
                if attempt == 1:
                    time.sleep(2)
                    continue
                return SendResult(False, "", to, text, f"network: {exc.reason}")
        return SendResult(False, "", to, text, "unreachable")
