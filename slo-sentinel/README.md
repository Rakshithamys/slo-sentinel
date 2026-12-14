# slo-sentinel

An SRE practice project: a small HTTP service (`orders-api`) with the
reliability tooling around it that a production service needs: SLIs and SLOs,
multi-window burn-rate alerts, a Grafana dashboard, runbooks, a postmortem
template, Kubernetes manifests with safe rollouts, CI in GitHub Actions and
Jenkins, and an error-budget release gate.

Failures can be injected with environment variables, so every alert can be
triggered and every runbook rehearsed on a laptop (see [docs/game-day.md](docs/game-day.md)).

## What is inside

| Area | Where | What it shows |
|---|---|---|
| Service | `app/` | Python standard library only. JSON logs, liveness and readiness probes, graceful shutdown (readiness fails first, then drain), low-cardinality route labels |
| Metrics | `app/metrics.py` | Counter, gauge and histogram with Prometheus text exposition, thread-safe, no client library |
| SLOs | `docs/slo.md` | Availability 99.5% and latency 99% < 300 ms over 30 days, with an error budget policy |
| Alerting | `monitoring/rules/` | Recording rules for the SLIs, multi-window multi-burn-rate alerts (14.4x/6x page, 3x/1x ticket), symptom alerts |
| Routing | `monitoring/alertmanager.yml` | Page vs ticket routes, inhibition of burn alerts while the service is down |
| Dashboard | `monitoring/grafana/` | Provisioned "SLO overview": budget left, burn rates, RED metrics, latency percentiles |
| Kubernetes | `k8s/` | Rolling update with `maxUnavailable: 0`, startup/liveness/readiness probes, HPA, PodDisruptionBudget, non-root read-only container, spread across nodes |
| CI/CD | `.github/workflows/ci.yml`, `Jenkinsfile` | Tests, shellcheck, `promtool`/`amtool`/`kubeconform` validation, image build, smoke test, error-budget gate, automatic rollback on a failed rollout |
| Tooling | `scripts/` | Error budget calculator (CLI + Prometheus), load generator, post-deploy smoke test |
| Incident docs | `docs/runbooks/`, `docs/postmortem-template.md` | Runbooks linked from every alert, blameless postmortem template |

## Architecture

```
 loadgen ──► orders-api :8080 ──/metrics──► Prometheus :9090 ──alerts──► Alertmanager :9093
                                                  │                         ├─ severity=page   → pager
                                                  ▼                         └─ severity=ticket → tickets
                                             Grafana :3000
```

## Quick start

Needs Python 3.10+ for the service and tests, and Docker for the full stack.

```bash
make test                 # 26 unit and HTTP tests, no dependencies to install
make run                  # service on http://localhost:8080
make up                   # service + load + Prometheus + Alertmanager + Grafana
```

Then open Grafana at http://localhost:3000 (admin / admin). The SLO overview
dashboard is the home page.

```bash
curl localhost:8080/api/orders
curl localhost:8080/metrics
```

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `PORT` | 8080 | listen port |
| `APP_VERSION` | dev | reported in `app_build_info` and `/` |
| `ERROR_RATE` | 0 | share of `/api` requests that fail with 500 (fault injection) |
| `EXTRA_LATENCY_MS` | 0 | latency added to every `/api` request (fault injection) |
| `LATENCY_JITTER_MS` | 20 | random extra latency, 0..value |
| `SHUTDOWN_GRACE_SECONDS` | 5 | time between failing readiness and exiting on SIGTERM |
| `LOG_LEVEL` | INFO | log level |

Invalid values stop the service at start-up with exit status 2, so a bad
config fails the rollout instead of running half-broken.

## Endpoints

| Path | Purpose |
|---|---|
| `GET /api/orders`, `GET /api/orders/{id}` | the business API (counted in the SLIs) |
| `GET /healthz` | liveness: the process is up |
| `GET /readyz` | readiness: 503 while draining on shutdown |
| `GET /metrics` | Prometheus metrics |

## Error budget from the command line

```bash
python3 scripts/error_budget.py --slo 99.5 --total 1200000 --errors 4100
python3 scripts/error_budget.py --prometheus http://localhost:9090 --window 30d --json
```
Exit status 1 when the budget is spent, which the Jenkins pipeline uses to block
feature deploys.

## Deploy to Kubernetes

```bash
docker build -t ghcr.io/<you>/slo-sentinel:1.0.0 .
docker push ghcr.io/<you>/slo-sentinel:1.0.0
kubectl apply -k k8s/
kubectl -n orders rollout status deployment/orders-api
```
Replace `ghcr.io/your-user` in `k8s/` and in the `runbook_url` annotations with
your own registry and GitHub user.

## Layout

```
app/                  service and metrics registry
tests/                unittest suites (metrics, service, error budget)
scripts/              error_budget.py, load.sh, smoke_test.sh
monitoring/           prometheus.yml, rules/, alertmanager.yml, grafana/
k8s/                  namespace, deployment, service, hpa, pdb, kustomization
docs/                 slo.md, game-day.md, runbooks/, postmortem-template.md
```

## License
MIT
