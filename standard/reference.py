"""Reference for gesture plans and results (docs/SPEC.md). It never captures, clicks or grants."""

import hashlib
import json
import re
from datetime import datetime, timedelta

PLAN = "wellmanifest.gesture/plan/v1alpha1"
RESULT = "wellmanifest.gesture/result/v1alpha1"
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_SCOPE = re.compile(rf"scope://(?![a-z0-9.-]*\.\.)[a-z0-9](?:[a-z0-9.-]{{0,61}}[a-z0-9])?(?:/{_LABEL}){{2,4}}")
_URI = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:[!#-;=?-\[\]_a-z~]{1,500}")
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_INSTANT = re.compile(r"urt:v1:instant:([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{0,5}[1-9])?Z)")
_OBSERVATION = {"source": "uri", "captured_at": "time", "width": "size", "height": "size", "target_digest": "digest"}
_TARGET = {"x": "offset", "y": "offset", "width": "size", "height": "size", "label": "text"}
_FIELDS = {
    PLAN: {"schema": "any", "id": "uri", "scope": "scope", "observation": _OBSERVATION, "target": _TARGET,
           "action": {"vocabulary": "uri", "value": "object"},
           "consent": {"by": "uri", "reference": "uri", "expires_at": "time"},
           "expires_at": "time", "max_age_seconds": "age", "expected": "text"},
    RESULT: {"schema": "any", "id": "uri", "plan": "digest", "executor": "uri", "started_at": "time",
             "finished_at": "time", "outcome": ("executed", "refused", "unknown"), "reason": "text?",
             "before": [_OBSERVATION], "after": [_OBSERVATION],
             "verification": [{"by": "uri", "verdict": ("met", "not_met"), "evidence": "uri"}]},
}


class GestureError(ValueError):
    """The record is malformed. ``code`` is stable."""

    def __init__(self, code, detail):
        super().__init__(f"{code}: {detail}")
        self.code = code


def _time(value):
    found = _INSTANT.fullmatch(value) if isinstance(value, str) else None
    if not found:
        raise GestureError("GESTURE-SHAPE", "time")
    try:
        return datetime.fromisoformat(found[1][:-1] + "+00:00")
    except ValueError as exc:
        raise GestureError("GESTURE-SHAPE", "time") from exc


def _check(shape, value, where):
    """A dict is a closed object, a list is that object or null, a tuple is an enumeration."""
    if isinstance(shape, list):
        if value is not None:
            _check(shape[0], value, where)
        return
    if isinstance(shape, dict):
        if not isinstance(value, dict) or set(value) != set(shape):
            raise GestureError("GESTURE-SHAPE", where)
        for field, kind in shape.items():
            _check(kind, value[field], f"{where}.{field}")
        return
    number = {"offset": (0, 65535), "size": (1, 65535), "age": (1, 60)}
    pattern = {"uri": _URI, "digest": _DIGEST, "scope": _SCOPE}
    if isinstance(shape, tuple):
        good = isinstance(value, str) and value in shape
    elif shape in number:
        good = type(value) is int and number[shape][0] <= value <= number[shape][1]
    elif shape in pattern:
        good = isinstance(value, str) and bool(pattern[shape].fullmatch(value))
    elif shape == "object":
        good = isinstance(value, dict) and bool(value)
    elif shape == "time":
        good = bool(_time(value))
    elif shape == "any" or (shape == "text?" and value is None):
        good = True
    else:
        good = isinstance(value, str) and len(value) <= 1000 and bool(value.strip())
    if not good:
        raise GestureError("GESTURE-SHAPE", where)


def _record(value, schema):
    if not isinstance(value, dict) or value.get("schema") != schema:
        raise GestureError("GESTURE-SHAPE", "schema")
    _check(_FIELDS[schema], value, "record")
    return value


def validate_plan(plan):
    _record(plan, PLAN)
    seen, target = plan["observation"], plan["target"]
    if target["x"] + target["width"] > seen["width"] or target["y"] + target["height"] > seen["height"]:
        raise GestureError("GESTURE-TARGET", "the target must lie inside the observed frame")
    if _time(plan["expires_at"]) <= _time(seen["captured_at"]):
        raise GestureError("GESTURE-TIME", "the plan expires before it was observed")
    return plan


def validate_result(result):
    _record(result, RESULT)
    outcome, after, verified = result["outcome"], result["after"], result["verification"]
    if (outcome == "executed") != (result["reason"] is None):
        raise GestureError("GESTURE-RESULT", "every outcome except executed needs a reason")
    if outcome == "executed" and result["before"] is None:
        raise GestureError("GESTURE-RESULT", "an executed action needs the look taken before it")
    if outcome == "refused" and after is not None:
        raise GestureError("GESTURE-RESULT", "a refused action has no effect to observe")
    if verified is not None and (after is None or verified["by"] == result["executor"]):
        raise GestureError("GESTURE-RESULT", "verification needs a later look and an independent verifier")
    if _time(result["finished_at"]) < _time(result["started_at"]):
        raise GestureError("GESTURE-TIME", "finished_at")
    if after is not None and _time(after["captured_at"]) < _time(result["finished_at"]):
        raise GestureError("GESTURE-TIME", "after")
    return result


def digest(record):
    """SHA-256 of the canonical JSON form."""
    raw = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def refusal(plan, look, at, results=()):
    """The first reason not to act at ``at``, or ``None``. ``look`` is a new observation of the target."""
    validate_plan(plan)
    _check(_OBSERVATION, look, "look")
    now, seen, taken = _time(at), plan["observation"], _time(look["captured_at"])
    if any(r["plan"] == digest(plan) and r["outcome"] != "refused" for r in map(validate_result, results)):
        return "already_used"
    if now >= _time(plan["expires_at"]):
        return "plan_expired"
    if now >= _time(plan["consent"]["expires_at"]):
        return "consent_expired"
    if look["source"] != seen["source"]:
        return "other_source"
    if (look["width"], look["height"]) != (seen["width"], seen["height"]):
        return "other_size"
    if not _time(seen["captured_at"]) <= taken <= now or now - taken > timedelta(seconds=plan["max_age_seconds"]):
        return "stale_look"
    if look["target_digest"] != seen["target_digest"]:
        return "target_changed"
    return None


def assess(plan, result):
    """State of one result: refused, violation, confirmed, not_confirmed or unknown."""
    validate_plan(plan)
    validate_result(result)
    if result["plan"] != digest(plan):
        raise GestureError("GESTURE-RESULT", "the result belongs to another plan")
    if result["outcome"] == "refused":
        return "refused"
    if result["before"] is not None and refusal(plan, result["before"], result["started_at"]):
        return "violation"
    after = result["after"]
    if result["verification"] is None or after["source"] != plan["observation"]["source"]:
        return "unknown"
    return "confirmed" if result["verification"]["verdict"] == "met" else "not_confirmed"


def _subject(plan, result):
    return {"scope": plan["scope"], "target": plan["id"], "property": "expected_outcome", "unit": "1",
            "frame": plan["observation"]["source"], "phenomenon": result["finished_at"], "region": None,
            "conditions": {"result": {"type": "text", "value": result["id"]}}}


def to_gap(plan, result):
    """URG gap for an action whose effect is unknown."""
    if assess(plan, result) != "unknown":
        raise GestureError("GESTURE-GAP", "only an unknown effect is a gap")
    return {"schema": "wellmanifest.urg/gap/v1alpha2", "id": "urn:uritime:gap:gesture-" + digest(result)[7:47],
            "revision": 1, "previous": None, **_subject(plan, result), "recognized_at": result["finished_at"],
            "recorded_at": result["finished_at"],
            "hypothesis": {"value": {"type": "boolean", "value": True}, "basis": plan["expected"]},
            "expected_evidence": "A later look at the same source, judged by someone other than the executor."}


def to_evidence(plan, result):
    """URG evidence for the same subject, from a verified result."""
    state = assess(plan, result)
    if state not in ("confirmed", "not_confirmed"):
        raise GestureError("GESTURE-GAP", "only a verified effect is evidence")
    return {"schema": "wellmanifest.urg/evidence/v1alpha1", "id": result["verification"]["evidence"],
            "source": result["verification"]["by"], **_subject(plan, result),
            "known_at": result["after"]["captured_at"], "outcome": "observed",
            "value": {"type": "boolean", "value": state == "confirmed"}}
