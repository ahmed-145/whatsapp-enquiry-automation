# What the manual version costs

This page exists because "saves you hours" is a claim, and a claim needs
arithmetic. Everything below is an assumption with the arithmetic shown, not a
measurement of a real agency.

## The assumption

For one enquiry, a person does five things:

| Step | Minutes |
| --- | --- |
| Notice the message and open the chat | 0.5 |
| Read it and work out what they want | 1.0 |
| Type a reply that asks for what is missing | 2.0 |
| Copy the details into a sheet or a note | 1.0 |
| Later: send a reminder before the viewing | 1.5 |

About 6 minutes per enquiry, of which the first four (4.5 minutes) are the
part this build does. The reminder is counted separately below.

## The arithmetic

The recorded run covers 43 enquiries in four days, which is about 75 a week at
the same rate, or 320 a month. Using the run's own numbers instead:

- 43 enquiries x 4.5 minutes = 194 minutes = **3.2 hours over four days** of first
  reply, qualification and logging.
- 7 bookings x 1.5 minutes = 10.5 minutes over four days of reminders.

At 320 enquiries a month, the same 4.5 minutes each is 24 hours a month, which
is most of a working week spent on the first reply.

## What is not removed

- **The viewing itself.** Someone still drives to the building and shows the
  unit. The bot only books it.
- **Price, paperwork, negotiation.** All escalated by design.
- **The judgement calls.** A person still reads the escalation summary and
  decides what to do.
- **Chasing a no-show.** Not in this build.

## What the bot does that the manual version does not

- Answers at 21:40 on a Saturday. The manual version answers at 09:00 on
  Sunday, by which time the person has messaged three other agencies.
- Says the same eight answers the same way every time, including the ones about
  commission and service charges that agents get wrong.
- Produces a weekly report of what came in, what was captured, what was booked
  and what it could not answer. The manual version produces a feeling.

## The honest comparison

| | Manual | This build |
| --- | --- | --- |
| First reply | next working morning | automatic reply on webhook receipt |
| Enquiries captured with area + budget | whoever remembered to write it down | 18 of 43 in the recorded run, every field attributed to the message that gave it |
| Viewings booked | depends on the thread | 7 in the run, with 12 reminders sent for them |
| What it could not answer | invisible | named in the weekly report |
| Cost | 3.2 hours over four days at 43 enquiries | About $1.60 a month in the [worked example](cloud-api.md): roughly 640 service replies inside the free tier, plus 100 delivered UAE utility reminders × $0.0157. Hosting is separate. |

Of the 43 enquiries, 22 supplied at least one lead field. Of those, 18 supplied
both area and budget and qualified in the recorded run.
