# Ticket 019: split r62-readback criterion evidence into single-task envelopes for gc-01 gc-02 gc-03

- **ID**: ticket-019
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-29
- **Authorization**: SESSION_EXECUTION_AUTHORIZATION

## Goal and scope

Split `docs/evidence/r62-readback.json` into three single-task `wellmanifest.urg/criterion-evidence-record/v1alpha1` envelopes pinned to PR #13 (`merge_commit: f55b480cb27b2a583a8e9049eca5d495aa004756`, 4 fixture files):

- `docs/evidence/r62-readback.json`: `wellmanifest/gesture-control/gc-03`
- `docs/evidence/r62-readback-gc01.json`: `wellmanifest/gesture-control/gc-01`
- `docs/evidence/r62-readback-gc02.json`: `wellmanifest/gesture-control/gc-02`

Preserves `authority: false`, `acceptance_granted: false`, and `production_gate: "HOLD"`.

## Acceptance criteria

- [x] AC-01: Each of the three evidence JSON files binds exactly one `task_ref` and matching `evidence_records` entry with 4/4 PR #13 fixture blob SHA-256 digests verified against Git, passing unit tests, URG/VA criterion audits, and `./project/governance-check.sh`.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
