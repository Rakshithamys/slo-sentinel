# Runbook: ErrorBudgetBurnFast / Medium / Slow

**What it means:** too many `/api` requests return 5xx, and at the current
rate the 30-day availability SLO (99.5%) will be missed.

## 1. Check impact (2 minutes)
- Grafana → *orders-api / SLO overview*: look at **Availability burn rate**
  and **Requests per second by status**.
- Is it all routes or one? Panel **Requests per second by route**, or:
  ```promql
  sum by (route, code) (rate(http_requests_total{job="orders-api",code=~"5.."}[5m]))
  ```
- Is it all pods or one?
  ```promql
  sum by (instance) (rate(http_requests_total{job="orders-api",code=~"5.."}[5m]))
  ```

## 2. Did something change?
- Recent deploy? `kubectl -n orders rollout history deployment/orders-api`
- Version running: `app_build_info` in Prometheus, or `curl <svc>/`.
- Config change (env vars such as `ERROR_RATE`)?
  `kubectl -n orders get deploy orders-api -o yaml | grep -A1 ERROR_RATE`

## 3. Mitigate first, debug later
| Situation | Action |
|---|---|
| Started right after a deploy | `kubectl -n orders rollout undo deployment/orders-api` |
| Only one pod fails | `kubectl -n orders delete pod <pod>` (the deployment replaces it) |
| Bad config value | fix the value and roll out; record it in the incident channel |
| Dependency outage | fail over or shed load; tell the dependency owner |

## 4. Confirm recovery
The 5m burn rate drops below 1 within minutes; the alert resolves when the
short window is clean. Keep watching the 1h line.

## 5. Afterwards
If more than 20% of the monthly budget was used, write a postmortem with
`docs/postmortem-template.md`.

## Logs
```bash
kubectl -n orders logs deploy/orders-api --since=30m | grep '"status": "5'
# locally:
docker compose logs orders-api --since 30m
```
