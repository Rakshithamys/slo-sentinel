#!/usr/bin/env python3
"""Report how much of the error budget a service has left.

Two modes:

  # From numbers you already have (e.g. from a report):
  python3 scripts/error_budget.py --slo 99.5 --total 1200000 --errors 4100

  # Straight from Prometheus, over the SLO window:
  python3 scripts/error_budget.py --slo 99.5 --prometheus http://localhost:9090 --window 30d

Exit status: 0 while budget remains, 1 when it is exhausted (useful as a
release gate in CI), 2 on bad input or when Prometheus cannot be reached.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass

TOTAL_QUERY = 'sum(increase(http_requests_total{{route=~"/api/.*"}}[{window}]))'
ERROR_QUERY = 'sum(increase(http_requests_total{{route=~"/api/.*",code=~"5.."}}[{window}]))'


@dataclass
class Budget:
    slo_percent: float
    total: float
    errors: float

    @property
    def allowed_errors(self) -> float:
        return self.total * (1 - self.slo_percent / 100)

    @property
    def availability_percent(self) -> float:
        return 100.0 if self.total == 0 else 100 * (1 - self.errors / self.total)

    @property
    def remaining_fraction(self) -> float:
        """1.0 = untouched, 0.0 = exactly spent, negative = overspent."""
        if self.allowed_errors == 0:
            return 1.0 if self.errors == 0 else -1.0
        return 1 - self.errors / self.allowed_errors

    @property
    def exhausted(self) -> bool:
        return self.remaining_fraction <= 0


def validate(slo: float, total: float, errors: float) -> None:
    if not 0 < slo < 100:
        raise ValueError("--slo must be between 0 and 100 (exclusive), e.g. 99.5")
    if total < 0 or errors < 0:
        raise ValueError("request counts must not be negative")
    if errors > total:
        raise ValueError("errors cannot exceed total requests")


def query_prometheus(base_url: str, promql: str, timeout: float = 10.0) -> float:
    url = base_url.rstrip("/") + "/api/v1/query?" + urllib.parse.urlencode({"query": promql})
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        payload = json.load(resp)
    if payload.get("status") != "success":
        raise RuntimeError(f"Prometheus query failed: {payload}")
    result = payload["data"]["result"]
    return float(result[0]["value"][1]) if result else 0.0


def render(budget: Budget) -> str:
    state = "EXHAUSTED - freeze risky releases" if budget.exhausted else "OK"
    return "\n".join([
        f"SLO target        : {budget.slo_percent:.3f}%",
        f"Requests          : {budget.total:,.0f}",
        f"Failed requests   : {budget.errors:,.0f}",
        f"Availability      : {budget.availability_percent:.4f}%",
        f"Allowed failures  : {budget.allowed_errors:,.0f}",
        f"Budget remaining  : {budget.remaining_fraction * 100:.1f}%",
        f"Status            : {state}",
    ])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--slo", type=float, default=99.5, help="availability SLO in percent (default 99.5)")
    parser.add_argument("--total", type=float, help="total requests in the window")
    parser.add_argument("--errors", type=float, help="failed requests in the window")
    parser.add_argument("--prometheus", help="Prometheus base URL, e.g. http://localhost:9090")
    parser.add_argument("--window", default="30d", help="SLO window for --prometheus (default 30d)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = parser.parse_args(argv)

    try:
        if args.prometheus:
            total = query_prometheus(args.prometheus, TOTAL_QUERY.format(window=args.window))
            errors = query_prometheus(args.prometheus, ERROR_QUERY.format(window=args.window))
        elif args.total is not None and args.errors is not None:
            total, errors = args.total, args.errors
        else:
            parser.error("give either --prometheus, or both --total and --errors")
        validate(args.slo, total, errors)
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    budget = Budget(args.slo, total, errors)
    if args.json:
        print(json.dumps({"slo_percent": budget.slo_percent, "total": total, "errors": errors,
                          "availability_percent": round(budget.availability_percent, 6),
                          "budget_remaining_percent": round(budget.remaining_fraction * 100, 3),
                          "exhausted": budget.exhausted}))
    else:
        print(render(budget))
    return 1 if budget.exhausted else 0


if __name__ == "__main__":
    sys.exit(main())
