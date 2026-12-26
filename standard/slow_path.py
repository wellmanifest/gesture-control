"""OqLLM slow-path routing, stale-TTL eviction, and explicit-transmission guard (gc-05)."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any

SCHEMA = "wellmanifest.gesture/slow-path-route/v1alpha1"
LANES = ("fast_local", "slow_oqllm", "reactor_hold")
PAYLOAD_CLASSES = ("metadata", "ocr_local", "frame_raw", "credential_secret")
REQUIRED_FIELDS = frozenset({
    "schema",
    "id",
    "plan",
    "emittedAt",
    "evaluatedAt",
    "ttlMs",
    "lane",
    "transmissionConsent",
    "outboundTarget",
    "payloadClasses",
    "executionAuthorized",
})

_URI_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:[!#-;=?-\[\]_a-z~]{1,500}$")
_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_URT_PREFIX = "urt:v1:instant:"
_URT_RE = re.compile(
    r"^urt:v1:instant:([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{0,5}[1-9])?)Z$"
)


class SlowPathError(ValueError):
    """Fail-closed validation error for slow-path routing requests."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"{code}: {message}")


_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _parse_urt_instant_us(value: Any, field: str) -> int:
    if not isinstance(value, str):
        raise SlowPathError("GC-SLOW-001", f"{field} must be a URT instant string")
    match = _URT_RE.match(value)
    if not match:
        raise SlowPathError("GC-SLOW-001", f"{field} is not a canonical URT instant")
    iso_body = match.group(1)
    if "." in iso_body:
        head, frac = iso_body.split(".", 1)
        iso_norm = f"{head}.{frac.ljust(6, '0')}"
    else:
        iso_norm = iso_body
    dt = datetime.fromisoformat(iso_norm).replace(tzinfo=timezone.utc)
    delta = dt - _EPOCH
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds


def validate_route_request(request: dict[str, Any]) -> tuple[int, int]:
    """Validate closed slow-path route request; returns (emitted_us, evaluated_us)."""
    if not isinstance(request, dict):
        raise SlowPathError("GC-SLOW-001", "request must be a JSON object")
    keys = set(request.keys())
    missing = sorted(REQUIRED_FIELDS - keys)
    extra = sorted(keys - REQUIRED_FIELDS)
    if missing or extra:
        raise SlowPathError(
            "GC-SLOW-001",
            f"field mismatch missing={missing} extra={extra}",
        )
    if request["schema"] != SCHEMA:
        raise SlowPathError("GC-SLOW-001", f"schema must equal {SCHEMA}")
    if not isinstance(request["id"], str) or not _URI_RE.match(request["id"]):
        raise SlowPathError("GC-SLOW-001", "id must be a valid URI")
    if not isinstance(request["plan"], str) or not _DIGEST_RE.match(request["plan"]):
        raise SlowPathError("GC-SLOW-001", "plan must be a lowercase sha256 digest")
    emitted_us = _parse_urt_instant_us(request["emittedAt"], "emittedAt")
    evaluated_us = _parse_urt_instant_us(request["evaluatedAt"], "evaluatedAt")
    if evaluated_us < emitted_us:
        raise SlowPathError("GC-SLOW-002", "evaluatedAt precedes emittedAt (clock rollback)")
    ttl_ms = request["ttlMs"]
    if isinstance(ttl_ms, bool) or not isinstance(ttl_ms, int) or ttl_ms < 1:
        raise SlowPathError("GC-SLOW-003", "ttlMs must be a positive integer")
    if request["lane"] not in LANES:
        raise SlowPathError("GC-SLOW-001", f"lane must be one of {LANES}")
    if not isinstance(request["transmissionConsent"], bool):
        raise SlowPathError("GC-SLOW-001", "transmissionConsent must be a boolean")
    outbound = request["outboundTarget"]
    if outbound is not None and (not isinstance(outbound, str) or not _URI_RE.match(outbound)):
        raise SlowPathError("GC-SLOW-001", "outboundTarget must be a valid URI or null")
    classes = request["payloadClasses"]
    if (
        not isinstance(classes, list)
        or not classes
        or any(not isinstance(item, str) or item not in PAYLOAD_CLASSES for item in classes)
        or len(set(classes)) != len(classes)
    ):
        raise SlowPathError("GC-SLOW-001", "payloadClasses must be a non-empty unique list of known classes")
    if request["executionAuthorized"] is not False:
        raise SlowPathError("GC-SLOW-004", "routing request cannot carry executionAuthorized=true")
    return emitted_us, evaluated_us


def route_slow_path(
    request: dict[str, Any],
    *,
    allowed_targets: set[str] | frozenset[str] | list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Produce a deterministic, non-executing slow-path routing decision."""
    emitted_us, evaluated_us = validate_route_request(request)
    age_us = evaluated_us - emitted_us
    ttl_ms = request["ttlMs"]
    ttl_us = ttl_ms * 1000
    lane = request["lane"]
    outbound = request["outboundTarget"]
    classes = request["payloadClasses"]

    def _result(decision: str, transmit: bool, reason: str) -> dict[str, Any]:
        return {
            "schema": "wellmanifest.gesture/slow-path-decision/v1alpha1",
            "id": request["id"],
            "plan": request["plan"],
            "lane": lane,
            "ageMs": age_us // 1000,
            "ageUs": age_us,
            "ttlMs": ttl_ms,
            "decision": decision,
            "transmit": transmit,
            "reason": reason,
            "executionAuthorized": False,
        }

    if "credential_secret" in classes:
        return _result("refused_secret_payload", False, "secret_transmission_forbidden")
    if age_us > ttl_us:
        return _result("dropped_stale", False, "ttl_expired")
    if lane == "slow_oqllm":
        if outbound is None:
            return _result("refused_missing_target", False, "outbound_target_required")
        if allowed_targets is not None and outbound not in set(allowed_targets):
            return _result("refused_target_not_allowed", False, "target_not_in_allowlist")
        if not request["transmissionConsent"]:
            return _result("refused_no_consent", False, "implicit_transmission_forbidden")
        return _result("route_oqllm", True, "explicit_consent_within_ttl")
    if outbound is not None:
        return _result("refused_implicit_transmission", False, "unexpected_outbound_target")
    if lane == "fast_local":
        return _result("local_only", False, "local_lane_no_egress")
    return _result("hold_reactor", False, "reactor_hold_no_egress")
