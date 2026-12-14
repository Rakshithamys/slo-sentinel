#!/usr/bin/env bash
# Send steady traffic to orders-api so the dashboards and alerts have data.
#
#   scripts/load.sh                       # http://localhost:8080, 10 req/s, forever
#   scripts/load.sh http://localhost:8080 20 300   # 20 req/s for 300 seconds
set -euo pipefail

BASE_URL="${1:-http://localhost:8080}"
RATE="${2:-10}"          # requests per second
DURATION="${3:-0}"       # seconds; 0 = run until stopped

if ! [[ "$RATE" =~ ^[0-9]+$ ]] || [ "$RATE" -lt 1 ]; then
  echo "rate must be a positive integer" >&2
  exit 2
fi
if ! [[ "$DURATION" =~ ^[0-9]+$ ]]; then
  echo "duration must be a whole number of seconds" >&2
  exit 2
fi

paths=("/api/orders" "/api/orders/7" "/api/orders/42" "/api/orders/999" "/api/orders/5000")
sleep_s=$(awk "BEGIN { printf \"%.3f\", 1 / $RATE }")
start=$(date +%s)
sent=0
failed=0

trap 'echo; echo "sent=$sent server_errors=$failed"; exit 0' INT TERM

echo "sending ~${RATE} req/s to ${BASE_URL} (Ctrl+C to stop)"
while :; do
  path="${paths[RANDOM % ${#paths[@]}]}"
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "${BASE_URL}${path}" || echo 000)
  sent=$((sent + 1))
  if [[ "$code" == 5* || "$code" == 000 ]]; then
    failed=$((failed + 1))
  fi
  if (( sent % (RATE * 10) == 0 )); then
    echo "sent=$sent server_errors=$failed"
  fi
  if (( DURATION > 0 && $(date +%s) - start >= DURATION )); then
    break
  fi
  sleep "$sleep_s"
done
echo "sent=$sent server_errors=$failed"
