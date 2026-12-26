# Ticket 013: Hold cross-plan execution on targets with open or unknown effect (gc-03)

- **ID**: ticket-013
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-26

## Goal and scope

Scope task `wellmanifest/gesture-control/gc-03` (r6.4 cross-plan unknown-effect finding):
hold execution across distinct plan IDs on the same `(scope, observation.source)` target
whenever another plan is open (`gesture.started`) or has `state == "unknown"` until independent
verification closes the gap.

## Acceptance criteria

- [x] AC-01: A new plan ID targeting the same `(scope, observation.source)` raises `GESTURE-BUSY` while another plan is `gesture.started` and `GESTURE-HOLD` while another plan has `state == "unknown"`.
- [x] AC-02: Repeating the same plan ID keeps its existing idempotent return behavior, refused plans create no hold, and independent sources/scopes are not blocked.
- [x] AC-03: Independent `verify()` (`confirmed` or `not_confirmed`) clears the hold and allows the next plan ID to run.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 52/100 |
| Complexity | M |
| Estimated effort | 51 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
