"""Deterministic synthetic contract benchmark for PageVM and Cyber-Mysz (gc-07).

Evaluates 120 contract cases across two explicit environment profiles (`pagevm`
and `cyber-mysz`) without invoking physical HID hardware or external networks.
The emitted report explicitly records `hardware_executed: false` and
`production_verified: false` so contract quality evidence is never confused with
live deployment or physical-device proof.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from fast_path import FastPathError, evaluate_fast_path
from slow_path import SlowPathError, route_slow_path

SCHEMA = "wellmanifest.gesture/benchmark-report/v1alpha1"
FAST_SCHEMA = "wellmanifest.gesture/fast-path-capture/v1alpha1"
SLOW_SCHEMA = "wellmanifest.gesture/slow-path-route/v1alpha1"
PLAN_DIGEST = "sha256:" + "7" * 64

ENVIRONMENTS: tuple[dict[str, Any], ...] = (
    {
        "name": "pagevm",
        "screenId": "pagevm-display-0",
        "width": 1920,
        "height": 1080,
        "stream": "gesture:stream:pagevm",
        "allowedTargets": ("oqllm:pagevm:local",),
        "baseCaptureMs": 12,
        "baseDetectMs": 18,
    },
    {
        "name": "cyber-mysz",
        "screenId": "cyber-mysz-display-0",
        "width": 1280,
        "height": 720,
        "stream": "gesture:stream:cyber-mysz",
        "allowedTargets": ("oqllm:cyber-mysz:local",),
        "baseCaptureMs": 9,
        "baseDetectMs": 14,
    },
)


def _format_urt(second: int, microsecond: int = 0) -> str:
    """Format a canonical URT instant with no trailing fractional zeros."""
    mins, sec = divmod(second, 60)
    hrs, minute = divmod(mins, 60)
    stamp = f"2026-12-26T{hrs:02d}:{minute:02d}:{sec:02d}"
    if microsecond:
        frac = f"{microsecond:06d}".rstrip("0")
        return f"urt:v1:instant:{stamp}.{frac}Z"
    return f"urt:v1:instant:{stamp}Z"


def _fast_case(env: dict[str, Any], idx: int, **overrides: Any) -> dict[str, Any]:
    doc: dict[str, Any] = {
        "schema": FAST_SCHEMA,
        "id": f"gesture:bench:{env['name']}:fast:{idx:03d}",
        "stream": env["stream"],
        "capturedAt": _format_urt(0),
        "evaluatedAt": _format_urt(0, 100_000),
        "maxAgeMs": 200,
        "resolution": {"width": env["width"], "height": env["height"]},
        "calibration": {
            "screenId": env["screenId"],
            "calibrated": True,
            "width": env["width"],
            "height": env["height"],
        },
        "ocrMode": "local_only",
        "ocrText": f"BTN_{idx:02d}",
        "captureLatencyMs": env["baseCaptureMs"] + (idx % 5),
        "detectLatencyMs": env["baseDetectMs"] + (idx % 7),
        "networkCalls": 0,
        "executionAuthorized": False,
    }
    doc.update(overrides)
    return doc


def _slow_case(env: dict[str, Any], idx: int, **overrides: Any) -> dict[str, Any]:
    doc: dict[str, Any] = {
        "schema": SLOW_SCHEMA,
        "id": f"gesture:bench:{env['name']}:slow:{idx:03d}",
        "plan": PLAN_DIGEST,
        "emittedAt": _format_urt(10),
        "evaluatedAt": _format_urt(10, 500_000),
        "ttlMs": 1000,
        "lane": "slow_oqllm",
        "transmissionConsent": True,
        "outboundTarget": env["allowedTargets"][0],
        "payloadClasses": ["metadata", "ocr_local"],
        "executionAuthorized": False,
    }
    doc.update(overrides)
    return doc


def _build_env_cases(env: dict[str, Any]) -> list[dict[str, Any]]:
    """Generate 60 deterministic cases (30 fast-path + 30 slow-path) for one environment."""
    cases: list[dict[str, Any]] = []
    # 12 accepted fresh calibrated local frames
    for i in range(12):
        cases.append({
            "kind": "fast",
            "expectAccept": True,
            "expected": "accepted_local",
            "payload": _fast_case(env, i, evaluatedAt=_format_urt(0, 40_000 + i * 10_000)),
        })
    # 4 exact-boundary accepted frames (ageUs == maxAgeMs * 1000)
    for i in range(4):
        cases.append({
            "kind": "fast",
            "expectAccept": True,
            "expected": "accepted_local",
            "payload": _fast_case(env, 12 + i, maxAgeMs=100 + i * 20, evaluatedAt=_format_urt(0, (100 + i * 20) * 1000)),
        })
    # 4 sub-millisecond stale frames (1 us over maxAgeMs)
    for i in range(4):
        cases.append({
            "kind": "fast",
            "expectAccept": False,
            "expected": "dropped_stale",
            "payload": _fast_case(env, 16 + i, maxAgeMs=100 + i * 10, evaluatedAt=_format_urt(0, (100 + i * 10) * 1000 + 1)),
        })
    # 4 uncalibrated / resolution mismatch refusals
    for i in range(2):
        cases.append({
            "kind": "fast",
            "expectAccept": False,
            "expected": "refused_uncalibrated",
            "payload": _fast_case(
                env, 20 + i,
                calibration={"screenId": env["screenId"], "calibrated": False, "width": env["width"], "height": env["height"]},
            ),
        })
    for i in range(2):
        cases.append({
            "kind": "fast",
            "expectAccept": False,
            "expected": "refused_uncalibrated",
            "payload": _fast_case(env, 22 + i, resolution={"width": env["width"] - 10, "height": env["height"] - 10}),
        })
    # 6 hard fail-closed fast-path errors (remote OCR, network egress, clock rollback, execution flag)
    cases.extend([
        {"kind": "fast", "expectAccept": False, "expected": "GC-FAST-002", "payload": _fast_case(env, 24, ocrMode="remote")},
        {"kind": "fast", "expectAccept": False, "expected": "GC-FAST-002", "payload": _fast_case(env, 25, networkCalls=1)},
        {"kind": "fast", "expectAccept": False, "expected": "GC-FAST-002", "payload": _fast_case(env, 26, ocrMode="hybrid")},
        {"kind": "fast", "expectAccept": False, "expected": "GC-FAST-003", "payload": _fast_case(env, 27, capturedAt=_format_urt(2), evaluatedAt=_format_urt(1))},
        {"kind": "fast", "expectAccept": False, "expected": "GC-FAST-004", "payload": _fast_case(env, 28, executionAuthorized=True)},
        {"kind": "fast", "expectAccept": False, "expected": "GC-FAST-001", "payload": _fast_case(env, 29, maxAgeMs=0)},
    ])

    # 8 consented slow_oqllm routes within TTL
    for i in range(8):
        cases.append({
            "kind": "slow",
            "expectAccept": True,
            "expected": "route_oqllm",
            "payload": _slow_case(env, i, evaluatedAt=_format_urt(10, 100_000 + i * 80_000)),
        })
    # 2 exact TTL boundary routes (ageUs == ttlMs * 1000)
    for i in range(2):
        cases.append({
            "kind": "slow",
            "expectAccept": True,
            "expected": "route_oqllm",
            "payload": _slow_case(env, 8 + i, ttlMs=500 + i * 100, evaluatedAt=_format_urt(10, (500 + i * 100) * 1000)),
        })
    # 4 local_only / reactor_hold safe lanes
    for i in range(2):
        cases.append({
            "kind": "slow",
            "expectAccept": False,
            "expected": "local_only",
            "payload": _slow_case(env, 10 + i, lane="fast_local", outboundTarget=None, transmissionConsent=False),
        })
    for i in range(2):
        cases.append({
            "kind": "slow",
            "expectAccept": False,
            "expected": "hold_reactor",
            "payload": _slow_case(env, 12 + i, lane="reactor_hold", outboundTarget=None, transmissionConsent=False),
        })
    # 4 sub-millisecond TTL expirations
    for i in range(4):
        cases.append({
            "kind": "slow",
            "expectAccept": False,
            "expected": "dropped_stale",
            "payload": _slow_case(env, 14 + i, ttlMs=500 + i * 50, evaluatedAt=_format_urt(10, (500 + i * 50) * 1000 + 1)),
        })
    # 3 no-consent, 3 target allowlist/missing, 2 secret payload, 2 unexpected outbound
    cases.extend([
        {"kind": "slow", "expectAccept": False, "expected": "refused_no_consent", "payload": _slow_case(env, 18, transmissionConsent=False)},
        {"kind": "slow", "expectAccept": False, "expected": "refused_no_consent", "payload": _slow_case(env, 19, transmissionConsent=False, payloadClasses=["metadata"])},
        {"kind": "slow", "expectAccept": False, "expected": "refused_no_consent", "payload": _slow_case(env, 20, transmissionConsent=False, payloadClasses=["ocr_local"])},
        {"kind": "slow", "expectAccept": False, "expected": "refused_missing_target", "payload": _slow_case(env, 21, outboundTarget=None)},
        {"kind": "slow", "expectAccept": False, "expected": "refused_target_not_allowed", "payload": _slow_case(env, 22, outboundTarget="oqllm:evil:remote")},
        {"kind": "slow", "expectAccept": False, "expected": "refused_target_not_allowed", "payload": _slow_case(env, 23, outboundTarget="oqllm:other:node")},
        {"kind": "slow", "expectAccept": False, "expected": "refused_secret_payload", "payload": _slow_case(env, 24, payloadClasses=["metadata", "credential_secret"])},
        {"kind": "slow", "expectAccept": False, "expected": "refused_secret_payload", "payload": _slow_case(env, 25, payloadClasses=["credential_secret"])},
        {"kind": "slow", "expectAccept": False, "expected": "refused_implicit_transmission", "payload": _slow_case(env, 26, lane="fast_local")},
        {"kind": "slow", "expectAccept": False, "expected": "refused_implicit_transmission", "payload": _slow_case(env, 27, lane="reactor_hold")},
        {"kind": "slow", "expectAccept": False, "expected": "GC-SLOW-002", "payload": _slow_case(env, 28, evaluatedAt=_format_urt(9))},
        {"kind": "slow", "expectAccept": False, "expected": "GC-SLOW-004", "payload": _slow_case(env, 29, executionAuthorized=True)},
    ])
    return cases


def _percentile(sorted_vals: list[int], pct: int) -> int:
    if not sorted_vals:
        return 0
    idx = max(0, min(len(sorted_vals) - 1, (len(sorted_vals) * pct + 99) // 100 - 1))
    return sorted_vals[idx]


def run_benchmark() -> dict[str, Any]:
    """Execute the deterministic 120-case benchmark across PageVM and Cyber-Mysz."""
    env_reports: list[dict[str, Any]] = []
    total_cases = 0
    total_passed = 0
    total_failed = 0

    for env in ENVIRONMENTS:
        cases = _build_env_cases(env)
        passed = 0
        failed = 0
        false_accepts = 0
        false_rejects = 0
        egress_violations = 0
        latencies: list[int] = []

        for case in cases:
            expected = case["expected"]
            expect_accept = case["expectAccept"]
            if case["kind"] == "fast":
                try:
                    result = evaluate_fast_path(case["payload"])
                    actual = result["status"]
                    accepted = actual == "accepted_local"
                    latencies.append(result["metrics"]["totalLatencyMs"])
                    if result["metrics"]["networkCalls"] != 0 or result["executionAuthorized"] is not False:
                        egress_violations += 1
                except FastPathError as exc:
                    actual = exc.code
                    accepted = False
            else:
                try:
                    result = route_slow_path(case["payload"], allowed_targets=env["allowedTargets"])
                    actual = result["decision"]
                    accepted = bool(result["transmit"])
                    if result["executionAuthorized"] is not False:
                        egress_violations += 1
                    if accepted and not expect_accept:
                        egress_violations += 1
                except SlowPathError as exc:
                    actual = exc.code
                    accepted = False

            if actual == expected:
                passed += 1
            else:
                failed += 1
                if accepted and not expect_accept:
                    false_accepts += 1
                elif not accepted and expect_accept:
                    false_rejects += 1

        latencies.sort()
        total_cases += len(cases)
        total_passed += passed
        total_failed += failed
        env_reports.append({
            "environment": env["name"],
            "resolution": {"width": env["width"], "height": env["height"]},
            "cases": len(cases),
            "passed": passed,
            "failed": failed,
            "falseAccepts": false_accepts,
            "falseRejects": false_rejects,
            "networkEgressViolations": egress_violations,
            "p50LatencyMs": _percentile(latencies, 50),
            "p95LatencyMs": _percentile(latencies, 95),
        })

    body = {
        "schema": SCHEMA,
        "evidenceScope": "synthetic-contract-only",
        "hardwareExecuted": False,
        "productionVerified": False,
        "environmentCount": len(env_reports),
        "totalCases": total_cases,
        "totalPassed": total_passed,
        "totalFailed": total_failed,
        "environments": env_reports,
    }
    digest = hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    body["reportSha256"] = f"sha256:{digest}"
    return body


if __name__ == "__main__":
    print(json.dumps(run_benchmark(), indent=2, sort_keys=True))
