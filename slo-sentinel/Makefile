.PHONY: help test run up down drill-errors drill-latency recover budget lint image

help:            ## Show this help
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

test:            ## Run unit and HTTP tests
	python3 -m unittest discover -s tests -t . -v

run:             ## Run the service locally on :8080
	python3 -m app.server

up:              ## Start the full stack (service, Prometheus, Alertmanager, Grafana)
	docker compose up -d --build

down:            ## Stop the stack
	docker compose down

drill-errors:    ## Inject 15% errors (game day drill 1)
	ERROR_RATE=0.15 docker compose up -d orders-api

drill-latency:   ## Inject 350 ms latency (game day drill 2)
	EXTRA_LATENCY_MS=350 docker compose up -d orders-api

recover:         ## Remove injected failures
	docker compose up -d orders-api

budget:          ## Error budget from local Prometheus (last 1h)
	python3 scripts/error_budget.py --prometheus http://localhost:9090 --window 1h

lint:            ## Check shell scripts
	shellcheck scripts/*.sh

image:           ## Build the container image (runs the tests inside the build)
	docker build -t slo-sentinel:local .
