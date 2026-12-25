# Ticket 010: Add OqLLM slow-path routing and stale-TTL contract (gc-05)

- **ID**: ticket-010
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION

## Goal and scope

Define the dependency-free OqLLM slow-path routing and stale-TTL contract (`gc-05`, `Scope-Ecosystem-Atlas-r6.2`) enforcing no implicit transmission, secret payload rejection, clock-rollback rejection, and non-executing routing decisions (`executionAuthorized: false`).

`SESSION_EXECUTION_AUTHORIZATION`: Authorized continuation (`"kontynuuj"`) executing unblocked `Scope-Ecosystem-Atlas-r6.2` work. Protected publication only.

## Acceptance criteria

- [x] AC-01: `schemas/slow-path-route.schema.json` defines the closed `wellmanifest.gesture/slow-path-route/v1alpha1` contract.
- [x] AC-02: `standard/slow_path.py` drops expired TTL requests (`ageMs > ttlMs`), rejects clock rollback, forbids implicit transmission without explicit consent or with unexpected `outboundTarget`, blocks `credential_secret` even with consent, and preserves `executionAuthorized: false`.
- [x] AC-03: `python3 -m unittest discover -s tests -v` and `./project/governance-check.sh` pass.

## Evidence

- Base SHA: `dc9a2cb`.
