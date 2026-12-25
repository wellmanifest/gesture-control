# Ticket 011: Add fast-path capture calibration, stale-frame, and local OCR contract (gc-04)

- **ID**: ticket-011
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION

## Goal and scope

Define the dependency-free fast-path capture/detect contract (`gc-04`, `Scope-Ecosystem-Atlas-r6.2`) covering screen calibration, resolution match, stale-frame eviction, strictly local OCR (`networkCalls == 0`), latency metrics, and `executionAuthorized: false`.

`SESSION_EXECUTION_AUTHORIZATION`: Authorized continuation (`"kontynuuuj"`) executing unblocked `Scope-Ecosystem-Atlas-r6.2` work. Protected publication only.

## Acceptance criteria

- [x] AC-01: `schemas/fast-path-capture.schema.json` defines `wellmanifest.gesture/fast-path-capture/v1alpha1`.
- [x] AC-02: `standard/fast_path.py` refuses uncalibrated/mismatched frames, drops stale frames (`ageMs > maxAgeMs`), rejects remote OCR / non-zero network calls / clock rollback / `executionAuthorized=true`, and emits deterministic metrics.
- [x] AC-03: `python3 -m unittest discover -s tests -v` and `./project/governance-check.sh` pass.

## Evidence

- Base SHA: `d42bad5` (`gc-05`, PR `#10`).
