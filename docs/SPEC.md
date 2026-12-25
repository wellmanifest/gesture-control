# Gesture plan and result

Status: experimental. The reference implementation is `standard/reference.py`.

A plan says which action is meant for which place on which screen. A result says what
happened. Capture, target detection and input belong to [other projects](ANALYSIS/GESTURE_SOURCES.md).

The loop is: observe, plan, look again, act or refuse, look once more, verify.

## 1. Observation

An observation has `source`, `captured_at`, `width`, `height` and `target_digest`. The digest is
SHA-256 over the pixels inside the target box: RGB, 8 bits per channel, row by row, without
padding. It covers the target only, so a clock elsewhere on the screen does not matter.
Times are inline UTC instants of [URT](https://github.com/uritime/urt).

## 2. Plan

| Field | Meaning |
| --- | --- |
| `id`, `scope` | Address of the plan and the project it belongs to |
| `observation`, `target` | The look the plan is based on, and a box in pixels inside it |
| `action` | `vocabulary` names the action format, `value` is the action in that format |
| `consent` | Who agreed, where that is recorded and when it ends |
| `expires_at` | End of the plan |
| `max_age_seconds` | Greatest age of the second look, 1 to 60 |
| `expected` | What a later look should show |

This standard does not interpret `action`. The executor validates it against its vocabulary.

## 3. Before the action

The executor takes a new look at the same box and calls `refusal`. The first reason wins:

| Reason | Rule |
| --- | --- |
| `already_used` | The plan was executed, or an attempt ended as `unknown` |
| `plan_expired`, `consent_expired` | The time is over |
| `other_source`, `other_size` | Another screen, or another resolution |
| `stale_look` | The new look is too old, from the future, or older than the plan |
| `target_changed` | The pixels of the target differ |

Without a reason the plan is still valid. That is not a permission: the executor applies its
own authorization as well. One plan is one action. After `unknown` a repetition could act
twice, so it needs a new plan. A refused plan can be tried again.

## 4. Result

`outcome` is `executed`, `refused` or `unknown`. `unknown` means that the executor does not know
whether the action happened, for example after a lost connection. `before` is the second look
and `after` the last one. The verifier must not be the executor. The first matching row wins:

| State | Rule |
| --- | --- |
| `refused` | The executor did not act |
| `violation` | It acted although `before` gives a reason to refuse |
| `unknown` | Nobody verified the effect, or `after` shows another source |
| `confirmed`, `not_confirmed` | The verifier says `met` or `not_met` |

An executed action without verification is `unknown`, not a success.

## 5. Mapping to URG

| Here | [URG](https://github.com/wellmanifest/urg) |
| --- | --- |
| `unknown` | A gap: is the expected outcome true? (`to_gap`) |
| `confirmed`, `not_confirmed` | Evidence with `true` or `false` for the same subject (`to_evidence`) |
| `refused`, `violation` | No record: the effect is not in question |

The subject is the plan and one result `id`. A later verification keeps that `id`, so its
evidence settles the gap.

## 6. Limits

- Equal pixels do not prove that a click has the same effect. A window can change between
  the second look and the action; a small `max_age_seconds` shortens that time.
- Records are not signed. The caller must protect them and check who wrote them.
- An animated target never matches its digest and is always refused.
- This file does not say how to survive a repeated call or a crash; [BUS.md](BUS.md) does.
- The fixtures are synthetic. No executor implements this contract yet.
