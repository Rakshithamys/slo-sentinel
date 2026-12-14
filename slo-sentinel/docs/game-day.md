# Game day: practise the alerts locally

These drills inject failures into the local stack and check that the right
alert fires, the dashboard shows it and the runbook leads to the fix. Write the
times down as you go; they make a good practice postmortem.

Start the stack and let it collect a few minutes of normal traffic:
```bash
docker compose up -d --build
```

## Drill 1: error spike → ErrorBudgetBurnFast
```bash
ERROR_RATE=0.15 docker compose up -d orders-api      # 15% of /api requests fail
```
Expected: the 5m burn rate on the dashboard jumps to about 30. Prometheus →
*Alerts* shows `ErrorBudgetBurnFast` pending, then firing after the 2-minute
`for`. (The 1h window needs enough bad minutes first; at a 15% error ratio
that takes a few minutes.)

Recover, as the runbook says (a "rollback" of the bad config):
```bash
ERROR_RATE=0.002 docker compose up -d orders-api
```
The 5m line falls below 1 and the alert resolves.

## Drill 2: slow responses → LatencyBudgetBurnFast
```bash
EXTRA_LATENCY_MS=350 docker compose up -d orders-api
```
Expected: p50/p95/p99 rise above 300 ms and `LatencyBudgetBurnFast` fires.
Recover with `EXTRA_LATENCY_MS=0 docker compose up -d orders-api`.

## Drill 3: target down → OrdersApiDown and inhibition
```bash
docker compose stop orders-api
```
Expected: `OrdersApiDown` fires after 1 minute; Alertmanager
(http://localhost:9093) shows burn-rate alerts muted by the inhibit rule.
Recover with `docker compose start orders-api`.

## Drill 4: graceful shutdown
```bash
docker compose kill -s SIGTERM orders-api & sleep 1; curl -i localhost:8080/readyz
```
Expected: `503 draining` while the app finishes in-flight requests, then it
exits cleanly after `SHUTDOWN_GRACE_SECONDS`. Start it again with
`docker compose start orders-api`.

## Check the error budget from the command line
```bash
python3 scripts/error_budget.py --prometheus http://localhost:9090 --window 1h
```
