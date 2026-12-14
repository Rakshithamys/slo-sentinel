import threading
import unittest

from app.metrics import Registry


class CounterTest(unittest.TestCase):
    def test_counts_per_label_set_and_renders_sorted(self):
        reg = Registry()
        c = reg.counter("jobs_total", "Jobs.", ["queue"])
        c.inc(queue="b")
        c.inc(2, queue="a")
        self.assertEqual(c.value(queue="a"), 2)
        text = reg.render()
        self.assertIn("# TYPE jobs_total counter", text)
        self.assertLess(text.index('jobs_total{queue="a"} 2'), text.index('jobs_total{queue="b"} 1'))

    def test_rejects_negative_increments_and_wrong_labels(self):
        c = Registry().counter("x_total", "X.", ["a"])
        with self.assertRaises(ValueError):
            c.inc(-1, a="1")
        with self.assertRaises(ValueError):
            c.inc(b="1")

    def test_label_values_are_escaped(self):
        reg = Registry()
        reg.counter("e_total", "E.", ["v"]).inc(v='a"b\\c\nd')
        self.assertIn('e_total{v="a\\"b\\\\c\\nd"} 1', reg.render())

    def test_thread_safe_increments(self):
        c = Registry().counter("t_total", "T.")

        def work():
            for _ in range(10_000):
                c.inc()

        threads = [threading.Thread(target=work) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(c.value(), 80_000)


class HistogramTest(unittest.TestCase):
    def test_buckets_are_cumulative_with_inf(self):
        reg = Registry()
        h = reg.histogram("lat_seconds", "Latency.", ["route"], buckets=(0.1, 0.3))
        for v in (0.05, 0.2, 0.3, 2.0):
            h.observe(v, route="/x")
        text = reg.render()
        self.assertIn('lat_seconds_bucket{route="/x",le="0.1"} 1', text)
        self.assertIn('lat_seconds_bucket{route="/x",le="0.3"} 3', text)  # 0.3 is inclusive
        self.assertIn('lat_seconds_bucket{route="/x",le="+Inf"} 4', text)
        self.assertIn('lat_seconds_count{route="/x"} 4', text)
        self.assertIn('lat_seconds_sum{route="/x"} 2.55', text)

    def test_invalid_buckets(self):
        with self.assertRaises(ValueError):
            Registry().histogram("h", "H.", buckets=())
        with self.assertRaises(ValueError):
            Registry().histogram("h", "H.", buckets=(0.1, 0.1))


class RegistryTest(unittest.TestCase):
    def test_duplicate_names_are_refused(self):
        reg = Registry()
        reg.gauge("g", "G.")
        with self.assertRaises(ValueError):
            reg.counter("g", "G again.")


if __name__ == "__main__":
    unittest.main()
