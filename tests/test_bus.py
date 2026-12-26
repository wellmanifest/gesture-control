import importlib.util
import json
import multiprocessing
import os
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "standard"))
import bus  # noqa: E402
import reference as gesture  # noqa: E402

EXAMPLE = json.loads((ROOT / "examples" / "loop.json").read_text())
PLAN, DONE = EXAMPLE["plan"], EXAMPLE["results"]["confirmed"]
LOOK, AFTER = DONE["before"], DONE["after"]
STREAM, ME = "urn:example:stream:1", DONE["executor"]
MET = {"by": "urn:example:verifier:1", "verdict": "met", "evidence": "urn:example:evidence:1"}


def at(second):
    return f"urt:v1:instant:2026-12-25T10:00:{second}Z"


def run_and_stop(path, key, marks):
    """Act once and end the process before the result is written."""
    def act(_action):
        Path(marks).write_text("acted")
        os._exit(7)
    bus.GestureLog(path, STREAM).run(key, ME, lambda: LOOK, act, lambda: at("06"))


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = self.folder / "gesture.sqlite"
        self.log = bus.GestureLog(self.path, STREAM)
        self.key = self.log.accept(PLAN)
        self.acted = []

    def run_plan(self, log=None, look=lambda: LOOK, act=None, now="06"):
        return (log or self.log).run(self.key, ME, look, act or self.acted.append, lambda: at(now))

    def raises(self, code, call, *args):
        with self.assertRaises(gesture.GestureError) as caught:
            call(*args)
        self.assertEqual(caught.exception.code, code)

    def types(self):
        return [event["type"] for event in self.log.events()]


class OnceTests(Base):
    def test_repeated_plan_returns_the_first_result(self):
        first = self.run_plan()
        self.assertEqual((first["outcome"], first["started_at"], self.acted), ("executed", at("06"), [PLAN["action"]]))
        self.assertEqual(self.run_plan(log=bus.GestureLog(self.path, STREAM)), first)
        self.assertEqual((len(self.acted), self.types()), (1, ["gesture.started", "gesture.result"]))

    def test_refused_plan_does_not_act_and_can_be_tried_again(self):
        changed = {**LOOK, "target_digest": "sha256:" + "c" * 64}
        self.assertEqual(self.run_plan(look=lambda: changed)["reason"], "target_changed")
        self.assertEqual(self.run_plan(look=lambda: 1 / 0)["reason"], "no usable look: ZeroDivisionError")
        self.assertEqual(self.acted, [])
        self.assertIsNone(self.log.events()[-1]["data"]["gap"])
        self.assertEqual(self.run_plan()["outcome"], "executed")

    def test_look_is_judged_at_the_time_after_it_was_taken(self):
        times = iter([at("05"), at("09"), at("09")])
        result = self.log.run(self.key, ME, lambda: LOOK, self.acted.append, lambda: next(times))
        self.assertEqual((result["reason"], self.acted), ("stale_look", []))

    def test_running_clock_gives_no_violation(self):
        times = iter([at("04"), at("06"), at("07")])
        result = self.log.run(self.key, ME, lambda: LOOK, self.acted.append, lambda: next(times))
        self.assertEqual((result["started_at"], result["finished_at"]), (at("06"), at("07")))
        self.assertEqual(self.log.events()[-1]["data"]["state"], "unknown")
        self.assertEqual(self.log.events()[0]["at"], at("04"))

    def test_failed_action_is_unknown_and_never_repeated(self):
        def act(action):
            self.acted.append(action)
            raise ConnectionError("private detail")
        result = self.run_plan(act=act)
        self.assertEqual((result["outcome"], result["reason"]), ("unknown", "the action failed: ConnectionError"))
        self.assertEqual(self.run_plan(), result)
        self.assertEqual(len(self.acted), 1)

    def test_parallel_attempts_act_once(self):
        codes = []
        together = threading.Barrier(6)

        def attempt():
            together.wait()
            try:
                self.run_plan(log=bus.GestureLog(self.path, STREAM), act=lambda a: (self.acted.append(a), time.sleep(.2)))
                codes.append("result")
            except gesture.GestureError as error:
                codes.append(error.code)
        threads = [threading.Thread(target=attempt) for _ in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len(self.acted), 1)
        self.assertEqual(len(codes), 6)  # nobody failed for another reason
        self.assertLessEqual(set(codes), {"GESTURE-BUSY", "result"})

    def test_process_that_stops_during_the_action(self):
        marks = self.folder / "acted"
        child = multiprocessing.get_context("spawn").Process(target=run_and_stop, args=(self.path, self.key, marks))
        child.start()
        child.join(30)
        self.assertEqual((child.exitcode, marks.read_text()), (7, "acted"))
        self.raises("GESTURE-BUSY", self.run_plan)
        self.assertEqual(self.log.status(at("08"))["open"], [{"plan": self.key, "seconds": 2.0}])
        [result] = self.log.recover(at("08"))
        self.assertEqual((result["outcome"], result["reason"]), ("unknown", "the executor stopped"))
        self.assertEqual(self.run_plan(), result)
        self.assertEqual((self.acted, self.log.recover(at("09"))), ([], []))

    def test_wrong_input_is_refused(self):
        self.raises("GESTURE-PLAN", self.log.run, "sha256:" + "0" * 64, ME, None, None, lambda: at("06"))
        self.raises("GESTURE-SHAPE", self.log.run, self.key, "me", None, None, lambda: at("06"))
        self.raises("GESTURE-SHAPE", self.log.accept, {**PLAN, "extra": 1})
        self.raises("GESTURE-SHAPE", bus.GestureLog, self.path, "no uri")
        self.raises("GESTURE-STREAM", bus.GestureLog, self.path, STREAM + "0")
        self.assertEqual(self.log.events(), [])


class EffectTests(Base):
    def test_unknown_effect_is_a_gap_until_it_is_verified(self):
        self.run_plan()
        gap = self.log.events()[-1]["data"]["gap"]
        self.assertEqual(self.log.status(at("07"))["unknown"], [gap["id"]])
        result = self.log.verify(self.key, AFTER, MET)
        event = self.log.events()[-1]
        self.assertEqual((event["data"]["state"], event["data"]["gap"], event["at"]),
                         ("confirmed", None, AFTER["captured_at"]))
        for field in ("scope", "target", "property", "phenomenon", "conditions"):
            self.assertEqual(event["data"]["evidence"][field], gap[field])
        self.assertEqual(self.log.status(at("09"))["unknown"], [])
        self.assertEqual(self.log.verify(self.key, AFTER, MET), result)
        self.assertEqual(len(self.log.events()), 3)
        self.raises("GESTURE-RESULT", self.log.verify, self.key, AFTER, {**MET, "verdict": "not_met"})
        self.assertEqual(self.run_plan(), result)

    def test_what_does_not_verify(self):
        self.raises("GESTURE-RESULT", self.log.verify, self.key, AFTER, MET)
        self.run_plan()
        self.raises("GESTURE-RESULT", self.log.verify, self.key, AFTER, {**MET, "by": ME})
        self.raises("GESTURE-RESULT", self.log.verify, self.key, {**AFTER, "source": "urn:example:other"}, MET)
        self.raises("GESTURE-RESULT", self.log.verify, self.key, AFTER, None)
        self.assertEqual(len(self.log.events()), 2)

    def _variant(self, suffix, *, scope=None, source=None):
        plan = json.loads(json.dumps(PLAN))
        plan["id"] = f"{PLAN['id']}-{suffix}"
        if scope is not None:
            plan["scope"] = scope
        if source is not None:
            plan["observation"]["source"] = source
        return plan

    def test_cross_plan_hold_blocks_new_plan_until_verified(self):
        other_plan = self._variant("next")
        other_key = self.log.accept(other_plan)
        other_source_plan = self._variant("other-source", source="urn:example:source:2")
        other_source_key = self.log.accept(other_source_plan)
        other_scope_plan = self._variant("other-scope", scope="scope://example.com/other/target")
        other_scope_key = self.log.accept(other_scope_plan)

        # Refused plan creates no hold across plan IDs.
        refused = self.run_plan(look=lambda: {**LOOK, "target_digest": "sha256:" + "c" * 64})
        self.assertEqual(refused["outcome"], "refused")
        self.assertEqual(
            self.log.run(other_key, ME, lambda: LOOK, self.acted.append, lambda: at("06"))["outcome"],
            "executed",
        )
        # Executed-but-unverified effect on the same (scope, source) holds a fresh plan ID.
        self.raises("GESTURE-HOLD", self.log.run, self.key, ME, lambda: LOOK, self.acted.append, lambda: at("06"))
        # Different source and different scope are not held.
        other_look = {**LOOK, "source": "urn:example:source:2"}
        self.assertEqual(
            self.log.run(other_source_key, ME, lambda: other_look, self.acted.append, lambda: at("06"))["outcome"],
            "executed",
        )
        self.assertEqual(
            self.log.run(other_scope_key, ME, lambda: LOOK, self.acted.append, lambda: at("06"))["outcome"],
            "executed",
        )
        self.assertEqual(len(self.acted), 3)
        # Independent verification releases the hold for the same (scope, source).
        self.log.verify(other_key, AFTER, MET)
        self.assertEqual(self.run_plan()["outcome"], "executed")
        self.assertEqual(len(self.acted), 4)

    def test_cross_plan_hold_blocks_open_attempt_and_unknown_outcome(self):
        next_key = self.log.accept(self._variant("after-unknown"))
        marks = self.folder / "acted-open"
        child = multiprocessing.get_context("spawn").Process(target=run_and_stop, args=(self.path, self.key, marks))
        child.start()
        child.join(30)
        self.assertEqual((child.exitcode, marks.read_text()), (7, "acted"))
        # Open gesture.started blocks a new plan ID on the same target.
        self.raises("GESTURE-BUSY", self.log.run, next_key, ME, lambda: LOOK, self.acted.append, lambda: at("07"))
        # Recovering to outcome=unknown still holds across plan IDs until independent proof.
        [recovered] = self.log.recover(at("08"))
        self.assertEqual(recovered["outcome"], "unknown")
        self.raises("GESTURE-HOLD", self.log.run, next_key, ME, lambda: LOOK, self.acted.append, lambda: at("08"))
        self.assertEqual(self.acted, [])
        self.log.verify(self.key, AFTER, {**MET, "verdict": "not_met"})
        fresh_look = {**LOOK, "captured_at": at("08")}
        self.assertEqual(
            self.log.run(next_key, ME, lambda: fresh_look, self.acted.append, lambda: at("09"))["outcome"],
            "executed",
        )
        self.assertEqual(len(self.acted), 1)


class OutboxTests(Base):
    def test_events_wait_until_they_are_delivered_in_order(self):
        self.run_plan()
        self.log.verify(self.key, AFTER, MET)
        got = []
        self.assertEqual(self.log.flush(lambda kind, event: 0), 0)
        self.assertEqual(self.log.status(at("09"))["waiting"], 3)
        self.assertEqual(self.log.flush(lambda kind, event: event["seq"] != 2 and (got.append(event) or 1)), 1)
        self.assertEqual(bus.GestureLog(self.path, STREAM).flush(lambda kind, event: got.append(event) or 1), 2)
        self.assertEqual(got, self.log.events())
        self.assertEqual([event["seq"] for event in got], [1, 2, 3])
        self.assertEqual(self.log.events(2), got[2:])
        self.assertEqual((self.log.flush(None), self.log.status(at("09"))["waiting"]), (0, 0))

    def test_crash_between_delivery_and_mark_sends_again(self):
        self.run_plan()
        got = []

        def stop(kind, event):
            got.append(event)
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.log.flush(stop)
        self.log.flush(lambda kind, event: got.append(event) or 1)
        last, applied = 0, []
        for event in got:
            if bus.order(last, event) == "next":
                applied, last = applied + [event], event["seq"]
        self.assertEqual((len(got), applied), (3, self.log.events()))
        self.assertEqual(bus.order(0, got[-1]), "missing")
        self.assertEqual(bus.order(2, got[-1]), "repeated")

    def test_events_do_not_carry_the_action(self):
        plan = json.loads(json.dumps(PLAN))
        plan["action"]["value"] = {"type": "text", "text": "typed-private-text"}
        self.key = self.log.accept(plan)
        self.run_plan()
        self.assertNotIn("typed-private-text", json.dumps(self.log.events()))

    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "jsonschema is not installed")
    def test_schema(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((ROOT / "schemas" / "event.schema.json").read_text())
        Draft202012Validator.check_schema(schema)
        check = Draft202012Validator(schema)
        self.run_plan()
        self.log.verify(self.key, AFTER, MET)
        events = self.log.events()
        for event in events:
            self.assertEqual(list(check.iter_errors(event)), [])
        for event in events:
            for field, value in (("seq", 0), ("type", "gesture.other"), ("at", "now"), ("plan", "x"), ("extra", 1),
                                 ("data", {}), ("data", None)):
                self.assertFalse(check.is_valid({**event, field: value}))
        self.assertFalse(check.is_valid({**events[0], "data": events[1]["data"]}))


def _has(module):
    try:
        return importlib.util.find_spec(module) is not None
    except ModuleNotFoundError:
        return False


@unittest.skipUnless(_has("uribus"), "uribus is not installed")
class UriBusTests(Base):
    URI = "proc://example/gesture/run"

    def test_plan_runs_once_through_the_real_bus(self):
        from uribus import InMemoryUriTransport, UriBus, UrtLogStore

        transport, bare, seen = InMemoryUriTransport(), [], []
        with closing(UrtLogStore(self.folder / "bus")) as store, closing(UriBus(store)) as runtime:
            runtime.register_handler(self.URI, lambda args, _: self.run_plan() if args["plan"] == self.key else None,
                                     allowed_roles=("executor",))
            runtime.register_handler("proc://example/bare/run", lambda args, _: bare.append(1) or {},
                                     allowed_roles=("executor",))

            def call(uri, key, actor):
                return runtime.call(uri, {"plan": self.key}, actor=actor, roles=("executor",), idempotency_key=key)
            callers = (("k1", "a"), ("k1", "a"), ("k2", "a"), ("k1", "b"))
            receipts = [call(self.URI, *caller) for caller in callers]
            for caller in callers:
                call("proc://example/bare/run", *caller)
        self.assertEqual({receipt["status"] for receipt in receipts}, {"succeeded"})
        self.assertTrue(all(receipt["result"] == receipts[0]["result"] for receipt in receipts))
        self.assertEqual((len(self.acted), len(bare)), (1, 3))  # the bus key alone does not protect a plan

        self.assertEqual(self.log.flush(transport.publish), 0)  # nobody listens yet
        transport.subscribe("gesture.>", lambda subject, event: seen.append(event))
        self.assertEqual(self.log.flush(transport.publish), 2)
        self.assertEqual(seen, self.log.events())

    @unittest.skipUnless(_has("uribus.subscriptions"), "this uribus has no durable cursors")
    def test_reader_continues_from_its_cursor(self):
        from uribus.record_builder import build_record
        from uribus.subscriptions import DurableSubscriptionStore

        self.run_plan()
        seen = self.log.events()
        records = [{**build_record(kind="log", uri=PLAN["scope"], source="gesture", event_id=event["id"],
                                   log_type=event["type"], metadata={"gesture_event": event}), "seq": event["seq"]}
                   for event in seen]
        with DurableSubscriptionStore(self.folder / "cursors.sqlite") as cursors:
            cursors.register("monitor", STREAM)
            page = cursors.fetch("monitor", STREAM, records)
            self.assertEqual([r["metadata"]["gesture_event"] for r in page], seen)
            cursors.resume("monitor", STREAM)  # the reader stopped before it confirmed
            self.assertEqual(len(cursors.fetch("monitor", STREAM, records)), 2)
            cursors.ack("monitor", STREAM, 2)
            self.assertEqual(cursors.fetch("monitor", STREAM, records), [])


if __name__ == "__main__":
    unittest.main()
