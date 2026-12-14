# Postmortem: <short title>

Blameless: we describe what happened and how the system allowed it, not who
made a mistake.

| | |
|---|---|
| Date | |
| Authors | |
| Status | draft / reviewed / actions done |
| Severity | SEV1 / SEV2 / SEV3 |
| Duration | detection → mitigation → resolution |
| Error budget used | __% of the 30-day availability budget |

## Summary
Two or three sentences: what broke, who was affected, how it was fixed.

## Impact
Requests failed or slowed, users or teams affected, data loss (yes/no).

## Timeline (UTC)
| Time | Event |
|---|---|
| | first bad request |
| | alert fired |
| | on-call acknowledged |
| | mitigation applied |
| | recovery confirmed |

## Root cause and trigger
What made the failure possible (root cause) and what set it off (trigger).

## Detection
How we found out. Did the alert fire early enough? Was anything noisy or missing?

## What went well / what went badly / where we got lucky

## Action items
| Action | Type (prevent / detect / mitigate) | Owner | Ticket | Due |
|---|---|---|---|---|
