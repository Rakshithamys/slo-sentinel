import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout

from scripts.error_budget import Budget, main, validate


class BudgetMathTest(unittest.TestCase):
    def test_half_spent(self):
        b = Budget(99.0, total=10_000, errors=50)  # 100 allowed
        self.assertAlmostEqual(b.allowed_errors, 100)
        self.assertAlmostEqual(b.remaining_fraction, 0.5)
        self.assertAlmostEqual(b.availability_percent, 99.5)
        self.assertFalse(b.exhausted)

    def test_overspent(self):
        b = Budget(99.9, total=100_000, errors=250)  # 100 allowed
        self.assertAlmostEqual(b.remaining_fraction, -1.5)
        self.assertTrue(b.exhausted)

    def test_no_traffic_means_untouched_budget(self):
        b = Budget(99.5, total=0, errors=0)
        self.assertEqual(b.remaining_fraction, 1.0)
        self.assertEqual(b.availability_percent, 100.0)

    def test_validation(self):
        for args in ((100, 10, 1), (0, 10, 1), (99, 10, 11), (99, -1, 0)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                validate(*args)


class CliTest(unittest.TestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_exit_codes_gate_releases(self):
        self.assertEqual(self.run_cli("--slo", "99.5", "--total", "1000000", "--errors", "1000")[0], 0)
        self.assertEqual(self.run_cli("--slo", "99.5", "--total", "1000000", "--errors", "9000")[0], 1)
        self.assertEqual(self.run_cli("--slo", "99.5", "--total", "10", "--errors", "20")[0], 2)

    def test_json_output(self):
        code, out, _ = self.run_cli("--slo", "99", "--total", "1000", "--errors", "5", "--json")
        data = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(data["budget_remaining_percent"], 50.0)

    def test_unreachable_prometheus_is_reported(self):
        code, _, err = self.run_cli("--prometheus", "http://127.0.0.1:9", "--slo", "99.5")
        self.assertEqual(code, 2)
        self.assertIn("error:", err)


if __name__ == "__main__":
    unittest.main()
