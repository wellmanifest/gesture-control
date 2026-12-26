from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "standard"))

from benchmark import run_benchmark  # noqa: E402


class BenchmarkTests(unittest.TestCase):
    def test_benchmark_covers_120_cases_across_two_environments(self) -> None:
        report = run_benchmark()
        self.assertEqual(report["schema"], "wellmanifest.gesture/benchmark-report/v1alpha1")
        self.assertEqual(report["evidenceScope"], "synthetic-contract-only")
        self.assertFalse(report["hardwareExecuted"])
        self.assertFalse(report["productionVerified"])
        self.assertEqual(report["environmentCount"], 2)
        self.assertEqual(report["totalCases"], 120)
        self.assertEqual(report["totalPassed"], 120)
        self.assertEqual(report["totalFailed"], 0)
        self.assertEqual([env["environment"] for env in report["environments"]], ["pagevm", "cyber-mysz"])
        for env in report["environments"]:
            self.assertEqual(env["cases"], 60)
            self.assertEqual(env["falseAccepts"], 0)
            self.assertEqual(env["falseRejects"], 0)
            self.assertEqual(env["networkEgressViolations"], 0)
            self.assertGreater(env["p50LatencyMs"], 0)
            self.assertGreaterEqual(env["p95LatencyMs"], env["p50LatencyMs"])

    def test_benchmark_report_digest_is_deterministic(self) -> None:
        first = run_benchmark()
        second = run_benchmark()
        self.assertEqual(first["reportSha256"], second["reportSha256"])
        self.assertTrue(first["reportSha256"].startswith("sha256:"))


if __name__ == "__main__":
    unittest.main()
