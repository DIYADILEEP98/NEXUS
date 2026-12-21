"""Boundary tests that work without a database or external model."""

from unittest import TestCase

from app.services.security_indicators import Counts, evaluate


class TestIndicators(TestCase):
    def test_empty(self):
        self.assertEqual(evaluate(Counts(0, 0, 0, 0)), [])

    def test_minimum_sample(self):
        self.assertEqual(evaluate(Counts(0, 4, 0, 0)), [])

    def test_ratio_below_half(self):
        self.assertEqual(evaluate(Counts(6, 5, 0, 0)), [])

    def test_ratio_exact_half(self):
        self.assertEqual(evaluate(Counts(5, 5, 0, 0))[0].code, "login_failures")

    def test_no_successes(self):
        self.assertEqual(len(evaluate(Counts(0, 5, 0, 0))), 1)

    def test_just_below_limits(self):
        self.assertEqual(evaluate(Counts(1, 0, 4, 2)), [])

    def test_rate_limit_boundary(self):
        self.assertEqual(evaluate(Counts(0, 0, 5, 0))[0].code, "rate_limits")

    def test_error_boundary(self):
        self.assertEqual(evaluate(Counts(0, 0, 0, 3))[0].level, "priority")

    def test_multiple_signals(self):
        codes = [s.code for s in evaluate(Counts(3, 7, 8, 9))]
        self.assertEqual(codes, ["server_errors", "login_failures", "rate_limits"])

    def test_invalid_counts(self):
        for value in [-1, 1.2, True, "4"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                Counts(value, 0, 0, 0)
