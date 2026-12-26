"""Fast-path capture calibration, stale-frame eviction, local OCR, and metrics (gc-04)."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any

SCHEMA = "wellmanifest.gesture/fast-path-capture/v1alpha1"
REQUIRED_FIELDS = frozenset({
    "schema",
    "id",
    "stream",
    "capturedAt",
    "evaluatedAt",
    "maxAgeMs",
    "resolution",
    "calibration",
    "ocrMode",
    "ocrText",
    "captureLatencyMs",
    "detectLatencyMs",
    "networkCalls",
    "executionAuthorized",
})

_URI_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:[!#-;=?-\[\]_a-z~]{1,500}$")
_URT_RE = re.compile(
    r"^urt:v1:instant:([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{0,5}[1-9])?)Z$"
)


class FastPathError(ValueError):
    """Fail-closed validation error for fast-path capture frames."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"{code}: {message}")


def _is_nonneg_int(val: Any, minimum: int = 0) -> bool:
    return not isinstance(val, bool) and isinstance(val, int) and val >= minimum


_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _parse_urt_us(val: Any, field: str) -> int:
    if not isinstance(val, str):
        raise FastPathError("GC-FAST-001", f"{field} must be a URT instant string")
    match = _URT_RE.match(val)
    if not match:
        raise FastPathError("GC-FAST-001", f"{field} is not a canonical URT instant")
    body = match.group(1)
    norm = f"{body.split('.', 1)[0]}.{body.split('.', 1)[1].ljust(6, '0')}" if "." in body else body
    delta = datetime.fromisoformat(norm).replace(tzinfo=timezone.utc) - _EPOCH
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds


def evaluate_fast_path(capture: dict[str, Any]) -> dict[str, Any]:
    """Validate and classify a local fast-path capture frame without network egress."""
    if not isinstance(capture, dict):
        raise FastPathError("GC-FAST-001", "capture must be a JSON object")
    keys = set(capture.keys())
    if keys != REQUIRED_FIELDS:
        raise FastPathError(
            "GC-FAST-001",
            f"field mismatch missing={sorted(REQUIRED_FIELDS - keys)} extra={sorted(keys - REQUIRED_FIELDS)}",
        )
    if capture["schema"] != SCHEMA:
        raise FastPathError("GC-FAST-001", f"schema must equal {SCHEMA}")
    for field in ("id", "stream"):
        if not isinstance(capture[field], str) or not _URI_RE.match(capture[field]):
            raise FastPathError("GC-FAST-001", f"{field} must be a valid URI")
    captured_us = _parse_urt_us(capture["capturedAt"], "capturedAt")
    evaluated_us = _parse_urt_us(capture["evaluatedAt"], "evaluatedAt")
    if evaluated_us < captured_us:
        raise FastPathError("GC-FAST-003", "evaluatedAt precedes capturedAt (clock rollback)")
    if not _is_nonneg_int(capture["maxAgeMs"], 1):
        raise FastPathError("GC-FAST-001", "maxAgeMs must be a positive integer")
    if capture["ocrMode"] != "local_only" or capture["networkCalls"] != 0 or isinstance(capture["networkCalls"], bool):
        raise FastPathError("GC-FAST-002", "fast path forbids remote OCR or network calls")
    if not isinstance(capture["ocrText"], str):
        raise FastPathError("GC-FAST-001", "ocrText must be a string")
    if not _is_nonneg_int(capture["captureLatencyMs"]) or not _is_nonneg_int(capture["detectLatencyMs"]):
        raise FastPathError("GC-FAST-001", "latency fields must be non-negative integers")
    if capture["executionAuthorized"] is not False:
        raise FastPathError("GC-FAST-004", "fast-path frame cannot carry executionAuthorized=true")

    res = capture["resolution"]
    cal = capture["calibration"]
    if (
        not isinstance(res, dict)
        or set(res.keys()) != {"width", "height"}
        or not _is_nonneg_int(res["width"], 1)
        or not _is_nonneg_int(res["height"], 1)
    ):
        raise FastPathError("GC-FAST-001", "invalid resolution")
    if (
        not isinstance(cal, dict)
        or set(cal.keys()) != {"screenId", "calibrated", "width", "height"}
        or not isinstance(cal["screenId"], str)
        or not cal["screenId"]
        or not isinstance(cal["calibrated"], bool)
        or not _is_nonneg_int(cal["width"], 1)
        or not _is_nonneg_int(cal["height"], 1)
    ):
        raise FastPathError("GC-FAST-001", "invalid calibration")

    age_us = evaluated_us - captured_us
    metrics = {
        "ageMs": age_us // 1000,
        "ageUs": age_us,
        "captureLatencyMs": capture["captureLatencyMs"],
        "detectLatencyMs": capture["detectLatencyMs"],
        "totalLatencyMs": capture["captureLatencyMs"] + capture["detectLatencyMs"],
        "ocrChars": len(capture["ocrText"]),
        "networkCalls": 0,
    }

    def _out(status: str, reason: str) -> dict[str, Any]:
        return {
            "schema": "wellmanifest.gesture/fast-path-decision/v1alpha1",
            "id": capture["id"],
            "stream": capture["stream"],
            "status": status,
            "reason": reason,
            "metrics": metrics,
            "executionAuthorized": False,
        }

    if not cal["calibrated"]:
        return _out("refused_uncalibrated", "screen_not_calibrated")
    if res["width"] != cal["width"] or res["height"] != cal["height"]:
        return _out("refused_uncalibrated", "resolution_mismatch")
    if age_us > capture["maxAgeMs"] * 1000:
        return _out("dropped_stale", "frame_stale")
    return _out("accepted_local", "local_calibrated_fresh")
