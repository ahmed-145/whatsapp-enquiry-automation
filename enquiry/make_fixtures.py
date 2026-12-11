"""Synthetic inbound conversations for the recorded run.

These are invented people writing to an invented agency. Nothing here comes
from a real inbox, a real client or a real listing. The mix is deliberate:
English and Arabic, typos, two areas in one message, a budget below anything
we have, an opt-out, a spam message, an out-of-hours enquiry, and a webhook
Meta retried (same message id twice).
"""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .transport import build_webhook

DUBAI = ZoneInfo("Asia/Dubai")

# (wa_id, name, [(local time, text), ...])
CONVERSATIONS: list[tuple[str, str, list[tuple[str, str]]]] = [
    ("+971501234501", "Sara Al Marzooqi", [
        ("2026-12-05T09:05", "Hi, saw the 1BR in Dubai Marina. Budget 1.2m. Can I view this week?"),
        ("2026-12-05T09:07", "1"),
    ]),
    ("+971501234502", "James Whitfield", [
        ("2026-12-05T09:41", "hello, looking for a 2 bed in business bay, budget 1.8m, viewing this weekend"),
    ]),
    ("+971501234503", "Fatima Hassan", [
        ("2026-12-05T10:12", "السلام عليكم، عايزة شقة في قرية جميرا بميزانية 700 الف، معاينة بكرة"),
    ]),
    ("+971501234504", "Omar Khalil", [
        ("2026-12-05T11:03", "what is your commission?"),
    ]),
    ("+971501234505", "Priya Nair", [
        ("2026-12-05T11:48", "is parking included?"),
        ("2026-12-05T11:52", "and is it furnished?"),
    ]),
    ("+971501234506", "Daniel Osei", [
        ("2026-12-05T13:20", "3 bed jvc under 900k"),
    ]),
    ("+971501234507", "Layla Ibrahim", [
        ("2026-12-05T14:02", "do you have anything in downtown under 1m?"),
        ("2026-12-05T14:04", "what about 1.6m then"),
    ]),
    ("+971501234508", "Ahmed Salem", [
        ("2026-12-05T15:30", "stop"),
    ]),
    ("+971501234509", "Nadia Farouk", [
        ("2026-12-05T16:11", "can i speak to a human please, this is about a viewing"),
    ]),
    ("+971501234510", "Tom Becker", [
        ("2026-12-05T17:02", "hi"),
        ("2026-12-05T17:05", "jbr, 2m, asap"),
        ("2026-12-05T17:08", "1"),
    ]),
    ("+971501234511", "Mariam Al Suwaidi", [
        ("2026-12-05T18:20", "كم عمولتكم على الايجار؟"),
    ]),
    ("+971501234512", "Karan Mehta", [
        ("2026-12-05T19:44", "do you work with banks for a mortgage?"),
    ]),
    ("+971501234513", "Grace Mensah", [
        ("2026-12-05T21:15", "can i book a viewing tomorrow?"),
        ("2026-12-05T21:18", "marina"),
        ("2026-12-05T21:19", "1.5m"),
    ]),
    ("+971501234514", "Yousef Haddad", [
        ("2026-12-06T08:55", "what time can i view"),
    ]),
    ("+971501234515", "Elena Petrova", [
        ("2026-12-06T09:30", "is the price negotiable on the marina one?"),
    ]),
    ("+971501234516", "Bilal Chaudhry", [
        ("2026-12-06T10:05", "jvc 650k rent, 2 bed"),
    ]),
    ("+971501234517", "Sophie Laurent", [
        ("2026-12-06T11:20", "hi, is the building freehold? can a foreigner buy?"),
    ]),
    ("+971501234518", "Mohamed Adel", [
        ("2026-12-06T12:40", "عايز اشوف حاجة في بزنس باي، 1.5 مليون، الاسبوع ده"),
        ("2026-12-06T12:43", "2"),
    ]),
    ("+971501234519", "Rania Mostafa", [
        ("2026-12-06T13:15", "what are the service charges and who pays dewa?"),
    ]),
    ("+971501234520", "Chris Doyle", [
        ("2026-12-06T14:02", "SELL YOUR PROPERTY FAST!!! best leads in dubai, visit cheap-deals.example"),
        ("2026-12-06T14:20", "hello?? anyone there"),
    ]),
    ("+971501234521", "Aisha Rahman", [
        ("2026-12-06T15:10", "hello"),
        ("2026-12-06T15:13", "dubai hills 3m buy"),
        ("2026-12-06T15:16", "2"),
    ]),
    ("+971501234522", "Victor Nguyen", [
        ("2026-12-06T16:40", "unsubscribe"),
    ]),
    ("+971501234523", "Hala Zayed", [
        ("2026-12-06T17:05", "is it furnished?"),
        ("2026-12-06T17:09", "and parking?"),
    ]),
    ("+971501234524", "Faisal Al Qahtani", [
        ("2026-12-06T18:30", "مارينا، 2 مليون، معاينة"),
    ]),
    ("+971501234525", "Isabel Costa", [
        ("2026-12-06T19:12", "1 bed marina under 800k?"),
    ]),
    ("+971501234526", "Yusra Khan", [
        ("2026-12-07T09:02", "hi, looking to rent in jvc, budget 50k a year, weekend viewing"),
        ("2026-12-07T09:06", "1"),
    ]),
    ("+971501234527", "Peter Novak", [
        ("2026-12-07T09:48", "hello, 2 bed in marina for rent, 90k, viewing saturday"),
    ]),
    ("+971501234528", "Salma Nabil", [
        ("2026-12-07T10:33", "my budget is 1,200,000 AED in business bay, can i see it saturday"),
    ]),
    ("+971501234529", "Ravi Menon", [
        ("2026-12-07T11:10", "call me"),
    ]),
    ("+971501234530", "Dalia Sherif", [
        ("2026-12-07T12:25", "عندكم ايه في دبي هيلز؟"),
        ("2026-12-07T12:28", "3 مليون"),
        ("2026-12-07T12:31", "معاينة"),
    ]),
    ("+971501234531", "Marc Dubois", [
        ("2026-12-07T13:40", "hello"),
    ]),
    ("+971501234532", "Nourhan Amin", [
        ("2026-12-07T14:15", "how much for the 2 bed in jbr"),
    ]),
    ("+971501234533", "Tariq Aziz", [
        ("2026-12-07T15:02", "3 bed"),
        ("2026-12-07T15:06", "for buying"),
    ]),
    ("+971501234534", "Lena Fischer", [
        ("2026-12-07T16:22", "do you have payment plans?"),
    ]),
    ("+971501234535", "Hassan Rizk", [
        ("2026-12-07T17:35", "hi, is the price negotiable and is parking included?"),
    ]),
    ("+971501234536", "Amal Gerges", [
        ("2026-12-07T18:10", "مش عايز رسايل"),
    ]),
    ("+971501234537", "Samir Haddad", [
        ("2026-12-07T19:20", "viewing saturday 10"),
    ]),
    ("+971501234538", "Zeina Touma", [
        ("2026-12-07T23:41", "hello, any 1 bed in marina?"),
    ]),
    ("+971501234539", "Karim Fathy", [
        ("2026-12-08T08:50", "whats the commission"),
        ("2026-12-08T08:54", "ok and is it furnished"),
    ]),
    ("+971501234540", "Dina Wahba", [
        ("2026-12-08T09:35", "stop messaging me"),
    ]),
    ("+971501234541", "Ali Reza", [
        ("2026-12-08T10:48", "2 bed downtown 3.5m buy, viewing next week"),
        ("2026-12-08T10:51", "1"),
    ]),
    ("+971501234542", "Mona Selim", [
        ("2026-12-08T11:30", "saw your listing, budget 1m, marina or jvc"),
        ("2026-12-08T11:33", "jvc then"),
        ("2026-12-08T11:36", "1"),
    ]),
    ("+971501234543", "Leila Chahine", [
        ("2026-12-08T12:10", "do you do property management for owners?"),
        ("2026-12-08T12:14", "i mean taking over the listing and handling the guests"),
        ("2026-12-08T12:19", "hello?"),
    ]),
]

# Meta retried a delivery: same message id, same body, a few minutes later.
REDELIVERIES = [("+971501234527", 0, 4), ("+971501234506", 0, 9)]


def build() -> list[dict]:
    payloads: list[tuple[datetime, dict]] = []
    counter = 0
    first_ids: dict[tuple[str, int], str] = {}
    for wa_id, name, messages in CONVERSATIONS:
        for index, (when, text) in enumerate(messages):
            counter += 1
            message_id = f"wamid.SYN{counter:05d}"
            first_ids[(wa_id, index)] = message_id
            stamp = datetime.fromisoformat(when).replace(tzinfo=DUBAI)
            payloads.append(
                (stamp, build_webhook(wa_id, name, text, message_id, stamp))
            )
    for wa_id, index, minutes in REDELIVERIES:
        original = next(
            (p for p in payloads if p[1]["entry"][0]["changes"][0]["value"]["messages"][0]["id"] == first_ids[(wa_id, index)]),
            None,
        )
        if original is None:
            continue
        stamp = original[0] + timedelta(minutes=minutes)
        payloads.append((stamp, original[1]))
    payloads.sort(key=lambda item: item[0])
    return [payload for _, payload in payloads]
