import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "standard"))
import reference as gesture  # noqa: E402

EXAMPLE = json.loads((ROOT / "examples" / "loop.json").read_text())


def at(second):
    return f"urt:v1:instant:2026-12-25T10:00:{second}Z"


def change(record, path, value):
    """Copy ``record`` with one value replaced; ``path`` is dotted."""
    copied = copy.deepcopy(record)
    *parents, last = path.split(".")
    inner = copied
    for name in parents:
        inner = inner[name]
    inner[last] = value
    return copied


class Base(unittest.TestCase):
    def setUp(self):
        self.plan = copy.deepcopy(EXAMPLE["plan"])
        self.results = copy.deepcopy(EXAMPLE["results"])
        self.done = self.results["confirmed"]
        self.look = self.done["before"]

    def refusal(self, path=None, value=None, now="06", plan=None, results=()):
        look = change(self.look, path, value) if path else self.look
        return gesture.refusal(plan or self.plan, look, at(now), results)

    def raises(self, code, call, *args):
        with self.assertRaises(gesture.GestureError) as caught:
            call(*args)
        self.assertEqual(caught.exception.code, code)


class BeforeTheAction(Base):
    def test_a_fresh_look_at_the_same_target_is_accepted(self):
        self.assertIsNone(self.refusal())

    def test_changed_target_is_refused(self):
        self.assertEqual(self.refusal("target_digest", "sha256:" + "c" * 64), "target_changed")

    def test_stale_look_is_refused(self):
        self.assertIsNone(self.refusal(now="07"))
        self.assertEqual(self.refusal(now="07.1"), "stale_look")
        self.assertEqual(self.refusal("captured_at", at("06.1")), "stale_look")
        plan = change(self.plan, "observation.captured_at", at("05.5"))
        self.assertEqual(self.refusal(plan=plan), "stale_look")

    def test_the_frame_of_the_plan_is_not_a_second_look_forever(self):
        self.assertIsNone(self.refusal("captured_at", at("00"), now="02"))
        self.assertEqual(self.refusal("captured_at", at("00")), "stale_look")

    def test_other_screen_or_resolution_is_refused(self):
        self.assertEqual(self.refusal("source", "urn:example:screen:2"), "other_source")
        self.assertEqual(self.refusal("width", 1280), "other_size")
        self.assertEqual(self.refusal("height", 720), "other_size")

    def test_plan_and_consent_end(self):
        for field, reason in (("expires_at", "plan_expired"), ("consent.expires_at", "consent_expired")):
            self.assertEqual(self.refusal(plan=change(self.plan, field, at("06"))), reason)
            self.assertIsNone(self.refusal(plan=change(self.plan, field, at("06.1"))))

    def test_one_plan_is_one_action(self):
        self.assertEqual(self.refusal(results=[self.done]), "already_used")
        self.assertEqual(self.refusal(results=[self.results["unknown"]]), "already_used")
        self.assertIsNone(self.refusal(results=[self.results["refused"]]))
        other = change(self.done, "plan", "sha256:" + "0" * 64)
        self.assertIsNone(self.refusal(results=[other]))

    def test_malformed_input_is_an_error_and_not_a_decision(self):
        self.raises("GESTURE-SHAPE", gesture.refusal, self.plan, {}, at("06"))
        self.raises("GESTURE-SHAPE", gesture.refusal, self.plan, self.look, "now")
        self.raises("GESTURE-SHAPE", gesture.refusal, self.plan, self.look, at("06"), [{}])


class AfterTheAction(Base):
    def test_examples(self):
        states = {name: gesture.assess(self.plan, result) for name, result in self.results.items()}
        self.assertEqual(states, {"confirmed": "confirmed", "unknown": "unknown", "refused": "refused",
                                  "verified_later": "confirmed"})
        self.assertEqual(gesture.to_gap(self.plan, self.results["unknown"]), EXAMPLE["gap"])
        self.assertEqual(gesture.to_evidence(self.plan, self.results["verified_later"]), EXAMPLE["evidence"])

    def test_an_unverified_action_is_not_a_success(self):
        self.assertEqual(gesture.assess(self.plan, change(self.done, "verification", None)), "unknown")
        self.assertEqual(gesture.assess(self.plan, change(self.done, "after.source", "urn:example:screen:2")), "unknown")
        failed = change(self.done, "verification.verdict", "not_met")
        self.assertEqual(gesture.assess(self.plan, failed), "not_confirmed")
        self.assertEqual(gesture.to_evidence(self.plan, failed)["value"], {"type": "boolean", "value": False})

    def test_acting_on_a_stale_frame_is_a_violation(self):
        for path, value in (("before.target_digest", "sha256:" + "c" * 64), ("before.captured_at", at("01"))):
            self.assertEqual(gesture.assess(self.plan, change(self.done, path, value)), "violation")
        lost = change(self.results["unknown"], "before.captured_at", at("01"))
        self.assertEqual(gesture.assess(self.plan, lost), "violation")
        self.assertEqual(gesture.assess(self.plan, change(lost, "before", None)), "unknown")

    def test_impossible_results_are_refused(self):
        cases = [(self.done, "reason", "text"), (self.done, "before", None), (self.done, "after", None),
                 (self.done, "verification.by", self.done["executor"]), (self.results["unknown"], "reason", None),
                 (self.results["refused"], "after", self.done["after"])]
        for record, path, value in cases:
            with self.subTest(path=path):
                self.raises("GESTURE-RESULT", gesture.validate_result, change(record, path, value))
        self.raises("GESTURE-RESULT", gesture.assess, change(self.plan, "expected", "Other"), self.done)
        self.raises("GESTURE-TIME", gesture.validate_result, change(self.done, "started_at", at("07.5")))
        self.raises("GESTURE-TIME", gesture.validate_result, change(self.done, "after.captured_at", at("06.5")))

    def test_only_the_matching_state_maps_to_urg(self):
        for name in ("confirmed", "refused"):
            self.raises("GESTURE-GAP", gesture.to_gap, self.plan, self.results[name])
        for name in ("unknown", "refused"):
            self.raises("GESTURE-GAP", gesture.to_evidence, self.plan, self.results[name])

    def test_gap_and_evidence_share_one_subject(self):
        gap, evidence = EXAMPLE["gap"], EXAMPLE["evidence"]
        for field in ("scope", "target", "property", "unit", "frame", "phenomenon", "region", "conditions"):
            self.assertEqual(gap[field], evidence[field])


class Shape(Base):
    def test_plan_rules(self):
        for path, value in (("target.x", 1841), ("target.y", 1057)):
            self.raises("GESTURE-TARGET", gesture.validate_plan, change(self.plan, path, value))
            gesture.validate_plan(change(self.plan, path, value - 1))
        self.raises("GESTURE-TIME", gesture.validate_plan, change(self.plan, "expires_at", at("00")))

    def malformed(self):
        for path, value in (("schema", "v0"), ("extra", 1), ("id", "plan"), ("id", 1), ("scope", "scope://a"),
                            ("observation.target_digest", "abc"), ("observation.width", 0), ("target.x", -1),
                            ("target.width", True), ("target.label", " "), ("target.label", "x" * 1001),
                            ("action.value", {}), ("action.value", "click"), ("action", None),
                            ("consent", None), ("consent.by", 5), ("expires_at", "2026"),
                            ("max_age_seconds", 0), ("max_age_seconds", 61), ("expected", None)):
            yield "plan", change(self.plan, path, value)
        for path, value in (("schema", "v0"), ("outcome", "done"), ("outcome", []), ("reason", " "),
                            ("before", {}), ("after", []), ("verification.verdict", "maybe"), ("plan", "x")):
            yield "result", change(self.done, path, value)

    def test_malformed_records_are_refused(self):
        check = {"plan": gesture.validate_plan, "result": gesture.validate_result}
        for kind, record in self.malformed():
            with self.subTest(record=record):
                self.raises("GESTURE-SHAPE", check[kind], record)
        self.raises("GESTURE-SHAPE", gesture.validate_plan, [])
        self.raises("GESTURE-SHAPE", gesture.validate_plan, change(self.plan, "expires_at", at("99")))

    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "jsonschema is not installed")
    def test_schemas_agree_with_the_reference(self):
        from jsonschema import Draft202012Validator
        check = {}
        for kind in ("plan", "result"):
            schema = json.loads((ROOT / "schemas" / f"{kind}.schema.json").read_text())
            Draft202012Validator.check_schema(schema)
            check[kind] = Draft202012Validator(schema)
        self.assertEqual(list(check["plan"].iter_errors(self.plan)), [])
        for result in self.results.values():
            self.assertEqual(list(check["result"].iter_errors(result)), [])
        for kind, record in self.malformed():
            with self.subTest(record=record):
                self.assertFalse(check[kind].is_valid(record))


if __name__ == "__main__":
    unittest.main()
