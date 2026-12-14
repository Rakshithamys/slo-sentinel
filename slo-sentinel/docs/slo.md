# orders-api service level objectives

## What users care about
Clients call `/api/orders` and `/api/orders/{id}`. They need an answer that is
correct and fast. Probes (`/healthz`, `/readyz`) and `/metrics` are excluded
from every SLI because they are machine traffic.

## SLIs

| SLI | Good event | Valid event | Source |
|---|---|---|---|
| Availability | `/api` response that is not 5xx | every `/api` response | `http_requests_total` |
| Latency | `/api` response served in at most 300 ms | every `/api` response | `http_request_duration_seconds_bucket{le="0.3"}` |

A 404 for an order that does not exist is a correct answer, so it counts as good.

## SLOs (rolling 30 days)

| SLO | Target | Error budget | Budget in requests at 1M req/month |
|---|---|---|---|
| Availability | 99.5% | 0.5% | 5,000 failed requests |
| Latency | 99% within 300 ms | 1% | 10,000 slow requests |

## Alerting policy
Multi-window, multi-burn-rate alerts (see `monitoring/rules/slo_rules.yml`):

| Severity | Burn rate | Long window | Short window | Budget used when it fires |
|---|---|---|---|---|
| page | 14.4 | 1h | 5m | 2% |
| page | 6 | 6h | 30m | 5% |
| ticket | 3 | 1d | 2h | 10% |
| ticket | 1 | 3d | 6h | 10% |

The short window makes an alert stop firing soon after the problem is fixed.

## Error budget policy
- **Budget above 50%:** ship normally.
- **Budget between 0% and 50%:** releases need a rollback plan; risky changes
  (schema changes, dependency upgrades) wait for a quiet window.
- **Budget exhausted:** feature releases stop. Only reliability fixes ship
  until the 30-day availability is back above target. The `Error budget gate`
  stage in the Jenkinsfile enforces this with `scripts/error_budget.py`.
- Any single incident that uses more than 20% of the budget gets a postmortem.
