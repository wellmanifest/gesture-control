# Gestures on URI Bus

Status: experimental. The reference implementation is `standard/bus.py`.

URI Bus can deliver a call twice, and an executor can stop in the middle of a click. The
gesture log makes sure that one [plan](SPEC.md) still leads to at most one action, and that
its events reach the readers. It adds no bus: it runs inside a
[URI Bus](https://github.com/uritime/uribus) handler.

```python
log = GestureLog("gesture.sqlite", "urn:example:stream:1")
key = log.accept(plan)

bus.register_handler("proc://example/gesture/run",
                     lambda args, envelope: log.run(args["plan"], executor, look, act, now),
                     allowed_roles=("executor",))
bus.call("proc://example/gesture/run", {"plan": key}, actor=actor, roles=("executor",),
         idempotency_key=key)

log.flush(transport.publish)
```

## 1. One action for one plan

The idempotency key of the bus protects a repeated call by the same caller with the same key.
The same plan with another key, or from another caller, runs again. The log therefore uses the
digest of the plan.

1. `run` writes `gesture.started` to disk before anything else. Only one process can do this.
2. It takes the new look and checks it with `refusal`.
3. It acts, then writes `gesture.result`.

| When the plan comes again | Answer |
| --- | --- |
| An attempt has no result yet | Error `GESTURE-BUSY` |
| The action was executed or is `unknown` | The first result, without an action |
| The attempt was refused | A new attempt |

If the process stops after step 1, nobody knows whether the action happened. `recover` closes
such attempts as `unknown`. Call it only when no executor is running, for example at start.
An action that raises an error is `unknown` too.

## 2. Events

An event has `stream`, `seq`, `id`, `type`, `at` (URT) and `plan`. `seq` starts at 1 and has no
holes. A result and its event are one record, so neither exists without the other.

| Type | `data` |
| --- | --- |
| `gesture.started` | `executor` |
| `gesture.result` | `result`, `state`, and the URG `gap` or `evidence` |

An unknown effect carries a [URG](https://github.com/wellmanifest/urg) gap. `verify` adds a
later look and an independent verdict; the new event carries the evidence for the same subject.

## 3. Delivery

`flush` sends waiting events in order and stops at the first one that has no receiver. An event
is marked as sent after the delivery, so a crash can repeat an event but never lose it. A reader
keeps the last `seq` it applied and uses `order`:

| Answer | What the reader does |
| --- | --- |
| `next` | Applies the event |
| `repeated` | Skips it |
| `missing` | Reads the hole with `events` first |

## 4. Monitoring

`status` gives, for one URT instant, the last `seq`, the number of `waiting` events, the `open`
attempts with their age, and the gaps of `unknown` effects.

## 5. Limits

- All executors of a plan must use the same log file, on a local disk. Two files do not know
  about each other.
- "Sent" means that a subscriber took the event, not that it stored it. The reader keeps its own
  position.
- Events carry the digest of the plan, not the action. The plan with the action is in the log
  file, so protect that file. `expected` is part of a gap and is visible to readers.
- The log authenticates nobody. The bus must check the caller and its role.
- The tests use a synthetic look and action. No real executor uses the log yet.
