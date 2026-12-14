"""orders-api: a small HTTP service instrumented for SRE work.

It serves a fake orders API and exposes Prometheus metrics, liveness and
readiness probes. Failures and slowness can be injected through environment
variables, so alerts, dashboards and runbooks can be exercised end to end.

Run:  python -m app.server
"""

from __future__ import annotations

import json
import logging
import os
import random
import re
import signal
import sys
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Dict, Optional, Tuple

from app.metrics import Registry

log = logging.getLogger("orders-api")

ORDER_PATH = re.compile(r"^/api/orders/(?P<order_id>[0-9]{1,9})$")


@dataclass
class Config:
    port: int = 8080
    version: str = "dev"
    error_rate: float = 0.0          # share of /api requests that fail with 500
    extra_latency_ms: int = 0        # added to every /api request
    latency_jitter_ms: int = 20      # random extra latency, 0..jitter
    shutdown_grace_seconds: float = 5.0

    @classmethod
    def from_env(cls, env: Optional[Dict[str, str]] = None) -> "Config":
        env = os.environ if env is None else env

        def number(name: str, default, cast):
            raw = env.get(name)
            if raw is None or raw == "":
                return default
            try:
                return cast(raw)
            except ValueError as exc:
                raise ValueError(f"{name} must be a number, got {raw!r}") from exc

        cfg = cls(
            port=number("PORT", 8080, int),
            version=env.get("APP_VERSION", "dev"),
            error_rate=number("ERROR_RATE", 0.0, float),
            extra_latency_ms=number("EXTRA_LATENCY_MS", 0, int),
            latency_jitter_ms=number("LATENCY_JITTER_MS", 20, int),
            shutdown_grace_seconds=number("SHUTDOWN_GRACE_SECONDS", 5.0, float),
        )
        if not 0.0 <= cfg.error_rate <= 1.0:
            raise ValueError("ERROR_RATE must be between 0 and 1")
        if cfg.extra_latency_ms < 0 or cfg.latency_jitter_ms < 0:
            raise ValueError("latency settings must not be negative")
        if not 0 <= cfg.port <= 65535:
            raise ValueError("PORT must be between 0 and 65535")
        return cfg


@dataclass
class Response:
    status: int
    body: bytes
    content_type: str = "application/json"
    headers: Dict[str, str] = field(default_factory=dict)


def json_response(status: int, payload) -> Response:
    return Response(status, (json.dumps(payload) + "\n").encode())


class OrdersApp:
    """Routing, business logic and instrumentation, independent of sockets."""

    def __init__(self, config: Config, rng: Optional[random.Random] = None,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic):
        self.config = config
        self.rng = rng or random.Random()
        self.sleep = sleep
        self.clock = clock
        self.ready = threading.Event()
        self.ready.set()

        self.registry = Registry()
        self.requests = self.registry.counter(
            "http_requests_total", "HTTP requests served, by method, route and status code.",
            ["method", "route", "code"])
        self.latency = self.registry.histogram(
            "http_request_duration_seconds", "HTTP request latency in seconds, by method and route.",
            ["method", "route"])
        self.in_flight = self.registry.gauge("http_requests_in_flight", "HTTP requests currently being served.")
        self.build_info = self.registry.gauge("app_build_info", "Always 1; labelled with the running version.",
                                              ["version"])
        self.start_time = self.registry.gauge("process_start_time_seconds",
                                              "Start time of the process since the Unix epoch, in seconds.")
        self.build_info.set(1, version=config.version)
        self.start_time.set(time.time())

    # -- routing ---------------------------------------------------------
    def route(self, method: str, path: str) -> Tuple[str, Callable[[], Response]]:
        """Return a low-cardinality route label and the handler for a request."""
        path = path.split("?", 1)[0]
        if method not in ("GET", "HEAD"):
            return "unmatched", lambda: json_response(405, {"error": "method not allowed"})
        if path == "/":
            return "/", self.index
        if path == "/healthz":
            return "/healthz", lambda: json_response(200, {"status": "ok"})
        if path == "/readyz":
            return "/readyz", self.readiness
        if path == "/metrics":
            return "/metrics", self.metrics
        if path == "/api/orders":
            return "/api/orders", self.list_orders
        match = ORDER_PATH.match(path)
        if match:
            order_id = int(match.group("order_id"))
            return "/api/orders/:id", lambda: self.get_order(order_id)
        return "unmatched", lambda: json_response(404, {"error": "not found"})

    def handle(self, method: str, path: str) -> Response:
        route, handler = self.route(method, path)
        start = self.clock()
        self.in_flight.inc()
        try:
            try:
                response = handler()
            except Exception:  # never let a bug take the process down
                log.exception("unhandled error on %s %s", method, path)
                response = json_response(500, {"error": "internal error"})
        finally:
            self.in_flight.dec()
        duration = self.clock() - start
        # The probes and /metrics are scraped constantly; keeping them out of
        # the request metrics keeps the SLI about real user traffic.
        if route not in ("/healthz", "/readyz", "/metrics"):
            self.requests.inc(method=method, route=route, code=str(response.status))
            self.latency.observe(duration, method=method, route=route)
        return response

    # -- handlers --------------------------------------------------------
    def index(self) -> Response:
        return json_response(200, {"service": "orders-api", "version": self.config.version,
                                   "endpoints": ["/api/orders", "/api/orders/{id}", "/healthz", "/readyz",
                                                 "/metrics"]})

    def readiness(self) -> Response:
        if self.ready.is_set():
            return json_response(200, {"status": "ready"})
        return json_response(503, {"status": "draining"})

    def metrics(self) -> Response:
        return Response(200, self.registry.render().encode(), "text/plain; version=0.0.4; charset=utf-8")

    def _simulate_work(self) -> Optional[Response]:
        delay_ms = self.config.extra_latency_ms + self.rng.randint(0, self.config.latency_jitter_ms)
        if delay_ms:
            self.sleep(delay_ms / 1000.0)
        if self.config.error_rate and self.rng.random() < self.config.error_rate:
            return json_response(500, {"error": "upstream dependency failed"})
        return None

    def list_orders(self) -> Response:
        failure = self._simulate_work()
        if failure:
            return failure
        orders = [{"id": i, "status": "shipped" if i % 3 else "pending"} for i in range(1, 6)]
        return json_response(200, {"orders": orders})

    def get_order(self, order_id: int) -> Response:
        failure = self._simulate_work()
        if failure:
            return failure
        if order_id == 0 or order_id > 1000:
            return json_response(404, {"error": f"order {order_id} not found"})
        return json_response(200, {"id": order_id, "status": "shipped" if order_id % 3 else "pending"})


def make_handler(app: OrdersApp):
    class Handler(BaseHTTPRequestHandler):
        server_version = "orders-api"
        protocol_version = "HTTP/1.1"

        def _serve(self):
            response = app.handle(self.command, self.path)
            self.send_response(response.status)
            self.send_header("Content-Type", response.content_type)
            self.send_header("Content-Length", str(len(response.body)))
            for name, value in response.headers.items():
                self.send_header(name, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(response.body)

        do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_PATCH = _serve

        def log_message(self, fmt, *args):  # structured access log instead of stderr lines
            log.info("request", extra={"fields": {"client": self.client_address[0], "request": self.requestline,
                                                  "status": args[1] if len(args) > 1 else ""}})

    return Handler


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {"ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"), "level": record.levelname.lower(),
                 "logger": record.name, "msg": record.getMessage()}
        entry.update(getattr(record, "fields", {}))
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        return json.dumps(entry)


def serve(config: Config) -> None:
    app = OrdersApp(config)
    server = ThreadingHTTPServer(("0.0.0.0", config.port), make_handler(app))
    server.daemon_threads = True

    def drain(signum, _frame):
        # Fail readiness first so the load balancer stops sending traffic,
        # then give in-flight requests time to finish before exiting.
        log.info("shutting down", extra={"fields": {"signal": signum, "grace_s": config.shutdown_grace_seconds}})
        app.ready.clear()
        threading.Timer(config.shutdown_grace_seconds, server.shutdown).start()

    signal.signal(signal.SIGTERM, drain)
    signal.signal(signal.SIGINT, drain)
    log.info("listening", extra={"fields": {"port": server.server_address[1], "version": config.version,
                                            "error_rate": config.error_rate,
                                            "extra_latency_ms": config.extra_latency_ms}})
    server.serve_forever()
    server.server_close()
    log.info("stopped")


def main() -> int:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO").upper(), handlers=[handler])
    try:
        config = Config.from_env()
    except ValueError as exc:
        log.error("invalid configuration: %s", exc)
        return 2
    serve(config)
    return 0


if __name__ == "__main__":
    sys.exit(main())
