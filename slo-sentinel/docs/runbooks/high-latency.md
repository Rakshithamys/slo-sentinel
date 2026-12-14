# Runbook: LatencyBudgetBurnFast / Medium

**What it means:** more than the allowed 1% of `/api` requests take longer
than 300 ms.

## 1. Where is the time going?
- Grafana panel **Latency percentiles** (p50, p95, p99). If p50 is also high,
  everything is slow (saturation, slow dependency). If only p99 is high, a
  subset is slow (one route, one pod, one noisy client).
- Per route:
  ```promql
  histogram_quantile(0.99, sum by (le, route) (rate(http_request_duration_seconds_bucket{job="orders-api"}[5m])))
  ```
- Per pod:
  ```promql
  histogram_quantile(0.99, sum by (le, instance) (rate(http_request_duration_seconds_bucket{job="orders-api"}[5m])))
  ```

## 2. Saturation?
- **In-flight requests** rising together with latency → requests queue up.
- CPU throttling: `kubectl -n orders top pods`; compare with the CPU request.
- HPA at its maximum? `kubectl -n orders get hpa orders-api`

## 3. Mitigate
| Cause | Action |
|---|---|
| Recent deploy | roll back |
| CPU bound, HPA maxed | raise `maxReplicas` or the CPU request |
| One slow pod | delete it |
| Slow dependency | reduce timeouts, enable fallbacks, contact the owner |

## 4. Confirm recovery
p99 under 300 ms and the 5m latency burn rate below 1.
