# Pointing this at the real WhatsApp Cloud API

The demo runs on a simulated transport so it can be shown without a business
number. This page is everything you need to replace that with the real thing,
including what it costs and what will get a number banned.

## 1. What you need

1. **A Meta Business account** (business.facebook.com), business-verified.
2. **The WhatsApp product added** to an app in developers.facebook.com.
3. **A phone number for the business.** Two routes, and they are not the same:
   - **A number already on the WhatsApp Business app** can be kept. Meta's
     coexistence flow (Embedded Signup for WhatsApp Business app users) connects
     an existing Business app number to the Cloud API, keeps the chat history in
     sync and lets the agency carry on replying one to one in the app. It is not
     self-service: it runs through an eligible Solution Partner or Tech Provider,
     the Business app must be version 2.24.17 or higher, and a number used by
     both apps is capped at 20 messages per second. Messages sent through the
     Cloud API are charged at Cloud API rates; messages sent from the Business
     app stay free. Source:
     https://developers.facebook.com/documentation/business-messaging/whatsapp/embedded-signup/onboarding-business-app-users
   - **A number on personal WhatsApp** cannot be moved onto the platform. Use a
     separate business line, or a dedicated test number for a pilot.

   The first question for an agency is therefore which app its number is on
   today, and the second is whether the provider it would go through is eligible
   for coexistence. If neither route is open, run the pilot on a dedicated test
   number.
4. **A permanent token**: a system user with `whatsapp_business_messaging` and
   `whatsapp_business_management`, so the token does not expire every 24 hours.
5. **The `phone_number_id`** of the business number (not the phone number
   itself, not the WABA id).
6. **A public HTTPS endpoint** for the webhook, and a verify token you choose.

A display name has to be approved for the number, and a business that messages
people outside a conversation needs an approved **utility template** for the
reminder (see section 4).

## 2. Environment variables

```bash
export WHATSAPP_TOKEN="EAAG..."            # permanent system-user token
export WHATSAPP_PHONE_NUMBER_ID="123456789012345"
```

`enquiry/transport.py` reads exactly those two in `CloudApiTransport.send()`.
Nothing else in the code changes: the pipeline, the store, the reminders and
the report are transport-agnostic.

## 3. Webhook

Meta posts the same JSON body the fixtures in this repo are built from
(`build_webhook()` in `enquiry/transport.py`). The receiver is included:

```bash
python -m enquiry.cli webhook --port 8080 --db /var/lib/enquiry/enquiry.db
```

It answers Meta's `hub.challenge` handshake with the `webhook_verify_token`
value from `config/agency.json` (add one), and passes every inbound message
through the same `Engine.handle()` the demo uses. Put it behind HTTPS (Caddy or
nginx with a certificate) and subscribe the app to the `messages` field.

Delivery receipts arrive as `statuses` with no `messages` array; they are
ignored on purpose.

## 4. What a reminder costs that a reply does not

A reply to someone who messaged you minutes ago is a **service message** inside
the 24-hour customer service window. A reminder sent 24 hours before a viewing
is almost always **outside** that window, so it must be a pre-approved
**utility template**, not free text. That means:

- Write the reminder as a template with variables (`{{1}}` area, `{{2}}` time)
  and submit it for approval once.
- Keep the wording in `config/agency.json` in step with the approved template.
- A reminder sent inside an open window is free; outside it, it is charged at
  the utility rate.

## 5. What it costs, checked 11 December 2026

Meta has charged **per message** since 1 July 2025; the old per-conversation
model is gone. Since **1 October 2026** service messages are no longer free
either: each business phone number gets **1,000 free service messages a month**,
then pays the service rate. Free messages also apply inside a free entry point
window (72 hours after someone messages you from a click-to-WhatsApp ad).

Rates from Meta's published USD rate card, effective 1 October 2026 (next
scheduled change: 1 January 2027):

| Market | Marketing | Utility | Authentication | Service |
| --- | --- | --- | --- | --- |
| United Arab Emirates (+971) | $0.0576 | $0.0157 | $0.0157 | $0.0157 |
| Egypt (+20) | $0.0644 | $0.0036 | $0.0036 | $0.0036 |

Sources:

- https://developers.facebook.com/docs/whatsapp/pricing/ (rules, free tier,
  customer service window, rate card links)
- the USD list-rate CSV linked from that page, retrieved 11 December 2026

### A worked scenario, not a quote

Take an agency the size of the one in this demo: 43 enquiries in four days,
about 320 a month, two replies each, roughly one in six turning into a booking.

| Item | Per month, in this scenario |
| --- | --- |
| Enquiries | ~320 |
| Replies (service messages) | ~640, inside the 1,000 free tier: $0.00 |
| Reminders (utility templates, mostly outside the 24-hour window) | ~100 delivered x $0.0157 = about **$1.60** |
| Host | whatever you already pay; a $5 VPS is enough |
| Meta business account | free |
| Phone line | carrier cost, not Meta's |

The $1.60 is a worked example for about 100 delivered utility reminders to UAE
numbers, not a quote. The recipient market (Egypt is $0.0036 a message), the
real mix of service and template messages, where the webhook is hosted, and
anything a Solution Partner or Tech Provider charges on top all move that
number.

Above 1,000 service messages a month the arithmetic is simple: each extra reply
is $0.0157 in the UAE, $0.0036 in Egypt. 3,000 service messages a month in the
UAE is 2,000 charged messages, about $31.

## 6. What gets a number banned

Automating a **personal** WhatsApp number with an unofficial library
(whatsapp-web.js, Baileys and the like) breaks WhatsApp's terms. Their Messaging
Guidelines (updated 23 September 2026) list "use of unofficial clients, bulk
messaging, auto-messaging, auto-dialing, or automation to harm WhatsApp or our
users" as adversarial behaviour and say accounts can be suspended. Their help
centre article on unauthorised automated messaging says the same and adds that
WhatsApp takes legal action against companies that build such tools.

The number that gets banned is the business owner's own phone, with their
contacts and their chat history on it. The Cloud API exists so this does not
happen: the business number is a separate line, provisioned through Meta, and
the automation is sanctioned.

Practical consequences:

- Do not point this at the owner's personal number.
- Do not use an unofficial library "just for the demo".
- Do not send anything the person did not start. This build has no outbound
  campaign path at all.

## 7. Order of work to go live

1. Create the Meta app, add WhatsApp, get the test number working with the
   token (the sandbox number is enough to prove the webhook).
2. Deploy the webhook behind HTTPS and point the app at it.
3. Add the real business number, verify the display name.
4. Submit the reminder template for approval.
5. Run a week in shadow mode: real messages, replies drafted but sent by a
   person, so the wording can be checked before it goes out unattended.
6. Switch the send on, keep the escalation path to the duty agent's number.
