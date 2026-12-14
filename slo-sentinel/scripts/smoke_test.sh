#!/usr/bin/env bash
# Post-deploy smoke test: fails fast if the service is not healthy.
#   scripts/smoke_test.sh http://localhost:8080
set -euo pipefail

BASE_URL="${1:-http://localhost:8080}"
RETRIES="${RETRIES:-20}"

wait_ready() {
  for _ in $(seq 1 "$RETRIES"); do
    if curl -fsS --max-time 2 "${BASE_URL}/readyz" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  echo "FAIL: ${BASE_URL}/readyz not ready after ${RETRIES}s" >&2
  return 1
}

expect() {
  local path="$1" want="$2" got
  got=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "${BASE_URL}${path}")
  if [ "$got" != "$want" ]; then
    echo "FAIL: GET ${path} returned ${got}, expected ${want}" >&2
    exit 1
  fi
  echo "ok   GET ${path} -> ${got}"
}

wait_ready
expect /healthz 200
expect /readyz 200
expect /api/orders 200
expect /api/orders/7 200
expect /api/orders/5000 404
expect /does-not-exist 404

if ! curl -fsS --max-time 5 "${BASE_URL}/metrics" | grep -q '^http_requests_total{'; then
  echo "FAIL: /metrics does not expose http_requests_total" >&2
  exit 1
fi
echo "ok   /metrics exposes http_requests_total"
echo "smoke test passed"
