from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "standard"))

from slow_path import SlowPathError, route_slow_path  # noqa: E402

PLAN = "sha256:" + "a" * 64


def _base(**overrides):
    doc = {
        "schema": "wellmanifest.gesture/slow-path-route/v1alpha1",
        "id": "gesture:route:001",
        "plan": PLAN,
        "emittedAt": "urt:v1:instant:2026-12-25T23:00:00Z",
        "evaluatedAt": "urt:v1:instant:2026-12-25T23:00:01Z",
        "ttlMs": 1500,
        "lane": "slow_oqllm",
        "transmissionConsent": True,
        "outboundTarget": "oqllm:reactor:local",
        "payloadClasses": ["metadata", "ocr_local"],
        "executionAuthorized": False,
    }
    doc.update(overrides)
    return doc


class SlowPathTests(unittest.TestCase):
    def test_consented_oqllm_within_ttl_routes_without_execution_authority(self) -> None:
        decision = route_slow_path(_base())
        self.assertEqual(decision["decision"], "route_oqllm")
        self.assertTrue(decision["transmit"])
        self.assertEqual(decision["ageMs"], 1000)
        self.assertFalse(decision["executionAuthorized"])

    def test_exact_ttl_boundary_is_not_stale(self) -> None:
        decision = route_slow_path(_base(ttlMs=1000))
        self.assertEqual(decision["decision"], "route_oqllm")
        self.assertTrue(decision["transmit"])

    def test_expired_ttl_drops_without_transmitting(self) -> None:
        decision = route_slow_path(_base(ttlMs=999))
        self.assertEqual(decision["decision"], "dropped_stale")
        self.assertFalse(decision["transmit"])
        self.assertEqual(decision["reason"], "ttl_expired")

    def test_implicit_transmission_refused_without_consent(self) -> None:
        decision = route_slow_path(_base(transmissionConsent=False))
        self.assertEqual(decision["decision"], "refused_no_consent")
        self.assertFalse(decision["transmit"])
        self.assertEqual(decision["reason"], "implicit_transmission_forbidden")

    def test_local_and_reactor_lanes_reject_unexpected_outbound_target(self) -> None:
        for lane in ("fast_local", "reactor_hold"):
            ok = route_slow_path(_base(lane=lane, outboundTarget=None, transmissionConsent=False))
            self.assertFalse(ok["transmit"])
            bad = route_slow_path(_base(lane=lane, outboundTarget="oqllm:remote:1", transmissionConsent=True))
            self.assertEqual(bad["decision"], "refused_implicit_transmission")
            self.assertFalse(bad["transmit"])

    def test_secret_payload_blocked_even_with_consent(self) -> None:
        decision = route_slow_path(_base(payloadClasses=["metadata", "credential_secret"]))
        self.assertEqual(decision["decision"], "refused_secret_payload")
        self.assertFalse(decision["transmit"])

    def test_rejects_clock_rollback_invalid_ttl_extra_keys_and_execution_flag(self) -> None:
        with self.assertRaises(SlowPathError):
            route_slow_path(_base(evaluatedAt="urt:v1:instant:2026-12-25T22:59:59Z"))
        with self.assertRaises(SlowPathError):
            route_slow_path(_base(ttlMs=True))
        with self.assertRaises(SlowPathError):
            route_slow_path(_base(ttlMs=0))
        with self.assertRaises(SlowPathError):
            route_slow_path(_base(executionAuthorized=True))
        extra = _base()
        extra["unexpected"] = 1
        with self.assertRaises(SlowPathError):
            route_slow_path(extra)

    def test_sub_millisecond_expiry_is_dropped_without_rounding(self) -> None:
        decision = route_slow_path(
            _base(evaluatedAt="urt:v1:instant:2026-12-25T23:00:01.0004Z", ttlMs=1000)
        )
        self.assertEqual(decision["decision"], "dropped_stale")
        self.assertEqual(decision["ageUs"], 1_000_400)
        self.assertFalse(decision["transmit"])

    def test_allowed_targets_rejects_unlisted_outbound_target(self) -> None:
        denied = route_slow_path(_base(), allowed_targets={"oqllm:reactor:approved"})
        self.assertEqual(denied["decision"], "refused_target_not_allowed")
        self.assertFalse(denied["transmit"])
        allowed = route_slow_path(_base(), allowed_targets={"oqllm:reactor:local"})
        self.assertEqual(allowed["decision"], "route_oqllm")
        self.assertTrue(allowed["transmit"])


if __name__ == "__main__":
    unittest.main()
