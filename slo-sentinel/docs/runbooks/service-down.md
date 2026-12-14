# Runbook: OrdersApiDown

**What it means:** Prometheus cannot scrape a target for 1 minute. The SLO
burn alerts are inhibited while this fires (see `monitoring/alertmanager.yml`).

## Steps
1. Are pods running?
   ```bash
   kubectl -n orders get pods -l app.kubernetes.io/name=orders-api -o wide
   kubectl -n orders describe pod <pod>     # events: OOMKilled, CrashLoopBackOff, image pull
   kubectl -n orders logs <pod> --previous  # logs of the crashed container
   ```
2. **OOMKilled** → raise the memory limit, then find the leak.
3. **CrashLoopBackOff after a deploy** → `kubectl -n orders rollout undo deployment/orders-api`.
   The app exits with status 2 on invalid configuration; check the env vars first.
4. **Pods fine, target down** → network policy, Service selector or scrape config:
   ```bash
   kubectl -n orders get endpoints orders-api
   kubectl -n orders port-forward deploy/orders-api 8080 && curl localhost:8080/metrics | head
   ```
5. Locally: `docker compose ps` and `docker compose logs orders-api`.
