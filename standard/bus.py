"""Durable log that runs one gesture plan at most once behind URI Bus (docs/BUS.md)."""

import json
import sqlite3
from contextlib import closing

from reference import (GestureError, _check, _time, assess, digest, refusal, to_evidence, to_gap, validate_plan,
                       validate_result)

EVENT = "wellmanifest.gesture/event/v1alpha1"
_TABLES = """
CREATE TABLE IF NOT EXISTS plans (digest TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, plan TEXT NOT NULL, body TEXT NOT NULL,
                                   sent INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS stream (only INTEGER PRIMARY KEY CHECK (only = 1), uri TEXT NOT NULL);
"""


def _text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


class GestureLog:
    """One SQLite file is one stream. Several processes may open the same file."""

    def __init__(self, path, stream):
        _check("uri", stream, "stream")
        self._path, self.stream = str(path), stream
        with closing(self._open()) as db:
            db.executescript(_TABLES)
            db.execute("INSERT OR IGNORE INTO stream VALUES (1, ?)", (stream,))
            if db.execute("SELECT uri FROM stream").fetchone()[0] != stream:
                raise GestureError("GESTURE-STREAM", "the file belongs to another stream")

    def _open(self):
        db = sqlite3.connect(self._path, timeout=10, isolation_level=None)
        db.execute("PRAGMA synchronous=FULL")
        return db

    def _write(self, change):
        """Run ``change`` in one transaction that excludes every other writer."""
        with closing(self._open()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                value = change(db)
                db.execute("COMMIT")
                return value
            except BaseException:
                db.execute("ROLLBACK")
                raise

    def _append(self, db, kind, key, at, data):
        seq = db.execute("SELECT COALESCE(MAX(seq), 0) + 1 FROM events").fetchone()[0]
        event = {"schema": EVENT, "id": f"{self.stream}:{seq}", "stream": self.stream, "seq": seq, "type": kind,
                 "at": at, "plan": key, "data": data}
        db.execute("INSERT INTO events (seq, plan, body) VALUES (?, ?, ?)", (seq, key, _text(event)))
        return event

    @staticmethod
    def _last(db, key):
        row = db.execute("SELECT body FROM events WHERE plan = ? ORDER BY seq DESC LIMIT 1", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    @staticmethod
    def _plan(db, key):
        row = db.execute("SELECT body FROM plans WHERE digest = ?", (key,)).fetchone()
        if row is None:
            raise GestureError("GESTURE-PLAN", "unknown plan")
        return json.loads(row[0])

    def _finish(self, db, plan, result):
        state = assess(plan, result)
        data = {"result": result, "state": state, "gap": to_gap(plan, result) if state == "unknown" else None,
                "evidence": to_evidence(plan, result) if state in ("confirmed", "not_confirmed") else None}
        at = result["after"]["captured_at"] if result["after"] else result["finished_at"]
        self._append(db, "gesture.result", result["plan"], at, data)
        return result

    def accept(self, plan):
        """Store a plan and return its digest. Only the digest travels over the bus."""
        key = digest(validate_plan(plan))
        self._write(lambda db: db.execute("INSERT OR IGNORE INTO plans VALUES (?, ?)", (key, _text(plan))))
        return key

    @staticmethod
    def _target(plan):
        return plan["scope"], plan["observation"]["source"]

    def _active_hold(self, db, target, exclude_key):
        rows = db.execute(
            "SELECT p.body, e.body FROM plans p "
            "JOIN events e ON e.plan = p.digest "
            "WHERE e.seq IN (SELECT MAX(seq) FROM events GROUP BY plan) "
            "AND p.digest != ?",
            (exclude_key,),
        ).fetchall()
        for plan_body, event_body in rows:
            if self._target(json.loads(plan_body)) != target:
                continue
            event = json.loads(event_body)
            if event["type"] == "gesture.started":
                return "GESTURE-BUSY", f"target held by open attempt {event['plan']}"
            if event["type"] == "gesture.result" and event["data"]["state"] == "unknown":
                return "GESTURE-HOLD", f"target held by unverified effect {event['plan']}"
        return None

    def run(self, key, executor, look, act, now):
        """Act at most once for the plan ``key`` and return its result.

        ``look()`` returns a new observation, ``act(action)`` performs the action, ``now()`` is a URT instant.
        """
        _check("uri", executor, "executor")
        claimed = now()

        def claim(db):
            plan, last = self._plan(db, key), self._last(db, key)
            if last and last["type"] == "gesture.started":
                raise GestureError("GESTURE-BUSY", "an attempt has no result yet")
            if last and last["data"]["result"]["outcome"] != "refused":
                return plan, None, last["data"]["result"]
            hold = self._active_hold(db, self._target(plan), key)
            if hold:
                raise GestureError(*hold)
            return plan, self._append(db, "gesture.started", key, claimed, {"executor": executor}), None

        plan, event, earlier = self._write(claim)
        if earlier:
            return earlier
        before, reason, outcome = None, None, "refused"
        try:
            before, started = look(), now()
            reason = refusal(plan, before, started)
        except Exception as error:  # nothing was done yet
            before, started, reason = None, claimed, f"no usable look: {type(error).__name__}"
        if reason is None:
            try:
                act(plan["action"])
                outcome = "executed"
            except Exception as error:  # it may have happened
                outcome, reason = "unknown", f"the action failed: {type(error).__name__}"
        result = self._result(event, started, outcome, reason, before, now())
        return self._write(lambda db: self._finish(db, plan, result))

    @staticmethod
    def _result(event, started, outcome, reason, before, finished):
        return validate_result({
            "schema": "wellmanifest.gesture/result/v1alpha1", "id": f"{event['id']}:result", "plan": event["plan"],
            "executor": event["data"]["executor"], "started_at": started, "finished_at": finished,
            "outcome": outcome, "reason": reason, "before": before, "after": None, "verification": None})

    def recover(self, now):
        """Close attempts without a result as ``unknown``. Call it only when no executor is running."""
        def close(db):
            rows = db.execute("SELECT body FROM events WHERE seq IN (SELECT MAX(seq) FROM events GROUP BY plan)")
            events = [event for event in (json.loads(row[0]) for row in rows) if event["type"] == "gesture.started"]
            return [self._finish(db, self._plan(db, event["plan"]),
                                 self._result(event, event["at"], "unknown", "the executor stopped", None, now))
                    for event in sorted(events, key=lambda event: event["seq"])]
        return self._write(close)

    def verify(self, key, after, verification):
        """Add a later look and an independent verdict to the result of the plan ``key``."""
        def add(db):
            plan, last = self._plan(db, key), self._last(db, key)
            if last is None or last["type"] != "gesture.result":
                raise GestureError("GESTURE-RESULT", "there is no result to verify")
            old = last["data"]["result"]
            new = validate_result({**old, "after": after, "verification": verification})
            if new == old:
                return old
            if old["verification"] is not None:
                raise GestureError("GESTURE-RESULT", "the result is already verified")
            if assess(plan, new) not in ("confirmed", "not_confirmed"):
                raise GestureError("GESTURE-RESULT", "this does not verify the effect")
            return self._finish(db, plan, new)
        return self._write(add)

    def events(self, after=0):
        """Events with a higher ``seq``, in order."""
        with closing(self._open()) as db:
            return [json.loads(row[0]) for row in
                    db.execute("SELECT body FROM events WHERE seq > ? ORDER BY seq", (after,))]

    def flush(self, publish):
        """Send waiting events in order; stop at the first one that ``publish`` does not deliver."""
        sent = 0
        with closing(self._open()) as db:
            waiting = db.execute("SELECT seq, body FROM events WHERE sent = 0 ORDER BY seq").fetchall()
        for seq, body in waiting:
            event = json.loads(body)
            if not publish(event["type"], event):
                break
            self._write(lambda db, seq=seq: db.execute("UPDATE events SET sent = 1 WHERE seq = ?", (seq,)))
            sent += 1
        return sent

    def status(self, now):
        """What a monitor needs: waiting events, open attempts and unknown effects at one instant."""
        with closing(self._open()) as db:
            waiting, seq = db.execute("SELECT COUNT(*) FILTER (WHERE sent = 0), COALESCE(MAX(seq), 0) FROM events").fetchone()
            last = [json.loads(row[0]) for row in db.execute(
                "SELECT body FROM events WHERE seq IN (SELECT MAX(seq) FROM events GROUP BY plan) ORDER BY seq")]
        return {"at": now, "seq": seq, "waiting": waiting,
                "open": [{"plan": event["plan"], "seconds": (_time(now) - _time(event["at"])).total_seconds()}
                         for event in last if event["type"] == "gesture.started"],
                "unknown": [event["data"]["gap"]["id"] for event in last
                            if event["type"] == "gesture.result" and event["data"]["gap"]]}


def order(last_seq, event):
    """How a reader that has applied ``last_seq`` treats an event: ``next``, ``repeated`` or ``missing``."""
    if event["seq"] <= last_seq:
        return "repeated"
    return "next" if event["seq"] == last_seq + 1 else "missing"
