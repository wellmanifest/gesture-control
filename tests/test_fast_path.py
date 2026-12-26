from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "standard"))

from fast_path import FastPathError, evaluate_fast_path  # noqa: E402


def _frame(**overrides):
    doc = {
        "schema": "wellmanifest.gesture/fast-path-capture/v1alpha1",
        "id": "gesture:frame:001",
        "stream": "gesture:stream:local",
        "capturedAt": "urt:v1:instant:2026-12-25T23:50:00Z",
        "evaluatedAt": "urt:v1:instant:2026-12-25T23:50:00.12Z",
        "maxAgeMs": 200,
        "resolution": {"width": 1920, "height": 1080},
        "calibration": {"screenId": "display-1", "calibrated": True, "width": 1920, "height": 1080},
        "ocrMode": "local_only",
        "ocrText": "OK",
        "captureLatencyMs": 14,
        "detectLatencyMs": 21,
        "networkCalls": 0,
        "executionAuthorized": False,
    }
    doc.update(overrides)
    return doc


class FastPathTests(unittest.TestCase):
    def test_accepts_fresh_calibrated_local_frame_with_metrics(self) -> None:
        result = evaluate_fast_path(_frame())
        self.assertEqual(result["status"], "accepted_local")
        self.assertEqual(result["metrics"]["ageMs"], 120)
        self.assertEqual(result["metrics"]["totalLatencyMs"], 35)
        self.assertEqual(result["metrics"]["ocrChars"], 2)
        self.assertEqual(result["metrics"]["networkCalls"], 0)
        self.assertFalse(result["executionAuthorized"])

    def test_drops_stale_frame_and_accepts_exact_boundary(self) -> None:
        self.assertEqual(evaluate_fast_path(_frame(maxAgeMs=120))["status"], "accepted_local")
        stale = evaluate_fast_path(_frame(maxAgeMs=119))
        self.assertEqual(stale["status"], "dropped_stale")
        self.assertEqual(stale["reason"], "frame_stale")

    def test_refuses_uncalibrated_or_mismatched_resolution(self) -> None:
        uncal = evaluate_fast_path(_frame(calibration={"screenId": "display-1", "calibrated": False, "width": 1920, "height": 1080}))
        self.assertEqual(uncal["status"], "refused_uncalibrated")
        self.assertEqual(uncal["reason"], "screen_not_calibrated")
        mismatch = evaluate_fast_path(_frame(resolution={"width": 1280, "height": 720}))
        self.assertEqual(mismatch["status"], "refused_uncalibrated")
        self.assertEqual(mismatch["reason"], "resolution_mismatch")

    def test_forbids_remote_ocr_network_rollback_and_execution_flag(self) -> None:
        with self.assertRaises(FastPathError):
            evaluate_fast_path(_frame(ocrMode="remote"))
        with self.assertRaises(FastPathError):
            evaluate_fast_path(_frame(networkCalls=1))
        with self.assertRaises(FastPathError):
            evaluate_fast_path(_frame(evaluatedAt="urt:v1:instant:2026-12-25T23:49:59Z"))
        with self.assertRaises(FastPathError):
            evaluate_fast_path(_frame(executionAuthorized=True))

    def test_sub_millisecond_stale_frame_is_dropped_without_rounding(self) -> None:
        stale = evaluate_fast_path(
            _frame(evaluatedAt="urt:v1:instant:2026-12-25T23:50:00.1204Z", maxAgeMs=120)
        )
        self.assertEqual(stale["status"], "dropped_stale")
        self.assertEqual(stale["metrics"]["ageUs"], 120_400)


if __name__ == "__main__":
    unittest.main()
