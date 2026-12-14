import json
import random
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from app.server import Config, OrdersApp, make_handler


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def make_app(**overrides):
    clock = FakeClock()
    cfg = Config(**{"latency_jitter_ms": 0, **overrides})
    return OrdersApp(cfg, rng=random.Random(7), sleep=clock.sleep, clock=clock), clock


class ConfigTest(unittest.TestCase):
    def test_reads_environment(self):
        cfg = Config.from_env({"PORT": "9000", "ERROR_RATE": "0.25", "EXTRA_LATENCY_MS": "300", "APP_VERSION": "1.2.0"})
        self.assertEqual((cfg.port, cfg.error_rate, cfg.extra_latency_ms, cfg.version), (9000, 0.25, 300, "1.2.0"))

    def test_rejects_bad_values(self):
        for env in ({"ERROR_RATE": "1.5"}, {"ERROR_RATE": "lots"}, {"EXTRA_LATENCY_MS": "-1"}, {"PORT": "70000"}):
            with self.subTest(env=env), self.assertRaises(ValueError):
                Config.from_env(env)


class RoutingTest(unittest.TestCase):
    def test_routes_and_status_codes(self):
        app, _ = make_app()
        cases = [("GET", "/", 200), ("GET", "/healthz", 200), ("GET", "/readyz", 200), ("GET", "/api/orders", 200),
                 ("GET", "/api/orders/7", 200), ("GET", "/api/orders/5000", 404), ("GET", "/nope", 404),
                 ("POST", "/api/orders", 405), ("GET", "/api/orders?page=2", 200)]
        for method, path, want in cases:
            with self.subTest(path=path, method=method):
                self.assertEqual(app.handle(method, path).status, want)

    def test_route_labels_stay_low_cardinality(self):
        app, _ = make_app()
        for i in range(1, 50):
            app.handle("GET", f"/api/orders/{i}")
            app.handle("GET", f"/random/{i}")
        text = app.registry.render()
        self.assertIn('route="/api/orders/:id"', text)
        self.assertIn('route="unmatched"', text)
        self.assertNotIn('route="/api/orders/7"', text)
        self.assertNotIn("/random/", text)

    def test_probes_and_metrics_are_not_counted_as_user_traffic(self):
        app, _ = make_app()
        for path in ("/healthz", "/readyz", "/metrics"):
            app.handle("GET", path)
        self.assertNotIn("http_requests_total{", app.registry.render())


class FaultInjectionTest(unittest.TestCase):
    def test_error_rate_produces_roughly_that_share_of_500s(self):
        app, _ = make_app(error_rate=0.2)
        codes = [app.handle("GET", "/api/orders").status for _ in range(2000)]
        share = codes.count(500) / len(codes)
        self.assertAlmostEqual(share, 0.2, delta=0.03)
        self.assertEqual(app.requests.value(method="GET", route="/api/orders", code="500"), codes.count(500))

    def test_extra_latency_lands_in_the_histogram(self):
        app, _ = make_app(extra_latency_ms=400)
        app.handle("GET", "/api/orders")
        text = app.registry.render()
        self.assertIn('http_request_duration_seconds_bucket{method="GET",route="/api/orders",le="0.3"} 0', text)
        self.assertIn('http_request_duration_seconds_bucket{method="GET",route="/api/orders",le="0.5"} 1', text)

    def test_handler_crash_becomes_500_not_a_dead_process(self):
        app, _ = make_app()
        app.list_orders = lambda: 1 / 0
        with self.assertLogs("orders-api", level="ERROR"):
            self.assertEqual(app.handle("GET", "/api/orders").status, 500)
        self.assertEqual(app.in_flight.value(), 0)


class ReadinessTest(unittest.TestCase):
    def test_draining_fails_readiness_but_not_liveness(self):
        app, _ = make_app()
        app.ready.clear()
        self.assertEqual(app.handle("GET", "/readyz").status, 503)
        self.assertEqual(app.handle("GET", "/healthz").status, 200)


class HttpServerTest(unittest.TestCase):
    """End to end over a real socket on a free port."""

    @classmethod
    def setUpClass(cls):
        cls.app = OrdersApp(Config(latency_jitter_ms=0, version="test"))
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.app))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path, timeout=5) as resp:
                return resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as err:
            return err.code, err.headers, err.read()

    def test_json_api(self):
        status, headers, body = self.get("/api/orders/7")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(json.loads(body), {"id": 7, "status": "shipped"})

    def test_metrics_exposition(self):
        self.get("/api/orders")
        status, headers, body = self.get("/metrics")
        text = body.decode()
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/plain; version=0.0.4"))
        self.assertIn('app_build_info{version="test"} 1', text)
        self.assertIn('http_requests_total{method="GET",route="/api/orders",code="200"}', text)

    def test_head_has_no_body(self):
        request = urllib.request.Request(self.base + "/healthz", method="HEAD")
        with urllib.request.urlopen(request, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.read(), b"")


if __name__ == "__main__":
    unittest.main()
